#!/usr/bin/env python3
"""Patch a musl 1.2.4 source tree so 32-bit ARM binaries never issue syscalls that Android 8.1's app seccomp filter kills.

Android's filter kills (SIGSYS) any syscall outside its allowlist, and child processes of an app inherit it. musl 1.2.x on
32-bit ARM first tries the newer syscalls (clock_gettime64, futex_time64, ppoll_time64, statx, ...), expecting -ENOSYS from
older kernels and then falling back to the classic ones correctly. Android kills instead of answering. So:
  1. every ARM syscall number in [386, 0xf0000) (everything newer than memfd_create/getrandom; the ARM private
     0xf0000+ range used for set_tls is excluded) now returns -ENOSYS WITHOUT entering the kernel, in the inline
     __syscallN helpers and in the cancellable-syscall path. musl's own fallbacks then do the right thing.
  2. clock_gettime no longer uses the vDSO (always the classic syscall).
  3. the resolver reads its nameservers from $RESOLV_CONF if set (Android has no /etc/resolv.conf; the app writes one)
  4. fstatat() on ARM only has a statx implementation, so it is reimplemented with the classic fstatat64 syscall.
This changes which syscalls OUR program makes; it does not touch or bypass the filter on the device.
  python3 patch_musl.py /path/to/musl-1.2.4"""
import re, sys, os

root = sys.argv[1]
LOW = 386   # first blocked syscall number (386 = bpf)

# 1a) inline syscall helpers
p = os.path.join(root, 'arch/arm/syscall_arch.h')
s = open(p).read()
macro = ('\n/* Android 8.1 seccomp: newer syscalls are answered with ENOSYS here instead of entering the kernel */\n'
         '#define __ANDROID_BLOCKED(n) ((unsigned long)((n) - %dL) < (0xf0000UL - %dUL))\n' % (LOW, LOW))
anchor = 'static inline long __syscall0(long n)'
assert anchor in s, 'syscall_arch.h layout differs from musl 1.2.4'
s = s.replace(anchor, macro.lstrip('\n') + '\n' + anchor, 1)
s, n = re.subn(r'(static inline long __syscall[0-6]\(long n[^)]*\)\n\{\n)', r'\1\tif (__ANDROID_BLOCKED(n)) return -38; /* ENOSYS */\n', s)
assert n == 7, 'expected 7 __syscallN helpers, found %d' % n
open(p, 'w').write(s)
print('patched %d inline syscall helpers' % n)

# 1b) cancellable path (assembly does the svc itself)
p = os.path.join(root, 'src/thread/pthread_cancel.c')
s = open(p).read()
m = re.search(r'long __syscall_cp_c\([^)]*\)\n\{\n', s)
assert m, 'pthread_cancel.c layout differs from musl 1.2.4'
s = s[:m.end()] + '\tif (nr >= %d && nr < 0xf0000) return -38; /* ENOSYS: Android seccomp */\n' % LOW + s[m.end():]
open(p, 'w').write(s)
print('patched __syscall_cp_c')

# 1c) do not use the vDSO for clock_gettime: always go through the (classic, allowed) syscall. On the device the kernel vDSO
#     has no 64-bit variant anyway; under qemu-user the emulator's vDSO does a time64 syscall that would confuse the check.
p = os.path.join(root, 'arch/arm/syscall_arch.h')
s = open(p).read()
s, n = re.subn(r'^#define VDSO_(USEFUL|CGT32_SYM|CGT32_VER|CGT_SYM|CGT_VER|CGT_WORKAROUND)\b.*\n', '', s, flags=re.M)
assert n == 6, 'expected 6 VDSO defines, found %d' % n
open(p, 'w').write(s)
print('removed %d VDSO defines' % n)

# 2) fstatat via fstatat64
p = os.path.join(root, 'src/stat/fstatat.c')
s = open(p).read()
new = '''
#if defined(__arm__)
/* Android-seccomp build: classic ARM EABI stat64 via fstatat64 (times are 32-bit in the kernel struct) */
struct kstat64_arm {
	unsigned long long st_dev;
	unsigned char pad0[4];
	unsigned long st_ino32;
	unsigned int st_mode;
	unsigned int st_nlink;
	unsigned long st_uid;
	unsigned long st_gid;
	unsigned long long st_rdev;
	unsigned char pad3[4];
	long long st_size;
	unsigned long st_blksize;
	unsigned long long st_blocks;
	unsigned long st_atime_s, st_atime_ns;
	unsigned long st_mtime_s, st_mtime_ns;
	unsigned long st_ctime_s, st_ctime_ns;
	unsigned long long st_ino;
} __attribute__((packed, aligned(4)));

int __fstatat(int fd, const char *restrict path, struct stat *restrict st, int flag)
{
	struct kstat64_arm k;
	int ret = __syscall(SYS_fstatat64, fd, path, &k, flag);
	if (ret) return __syscall_ret(ret);
	*st = (struct stat){
		.st_dev = k.st_dev, .st_ino = k.st_ino, .st_mode = k.st_mode, .st_nlink = k.st_nlink,
		.st_uid = k.st_uid, .st_gid = k.st_gid, .st_rdev = k.st_rdev, .st_size = k.st_size,
		.st_blksize = k.st_blksize, .st_blocks = k.st_blocks,
		.st_atim.tv_sec = k.st_atime_s, .st_atim.tv_nsec = k.st_atime_ns,
		.st_mtim.tv_sec = k.st_mtime_s, .st_mtim.tv_nsec = k.st_mtime_ns,
		.st_ctim.tv_sec = k.st_ctime_s, .st_ctim.tv_nsec = k.st_ctime_ns,
#if _REDIR_TIME64
		.__st_atim32.tv_sec = k.st_atime_s, .__st_atim32.tv_nsec = k.st_atime_ns,
		.__st_mtim32.tv_sec = k.st_mtime_s, .__st_mtim32.tv_nsec = k.st_mtime_ns,
		.__st_ctim32.tv_sec = k.st_ctime_s, .__st_ctim32.tv_nsec = k.st_ctime_ns,
#endif
	};
	return 0;
}
weak_alias(__fstatat, fstatat);
#else
'''
i = s.index('struct statx {')
open(p, 'w').write(s[:i] + new + s[i:] + '\n#endif\n')
print('patched fstatat.c')

# 4) resolver config path from the environment (Android has no /etc/resolv.conf; without it musl asks 127.0.0.1 and fails)
p = os.path.join(root, 'src/network/resolvconf.c')
s = open(p).read()
a = 'f = __fopen_rb_ca("/etc/resolv.conf", &_f, _buf, sizeof _buf);'
assert a in s, 'resolvconf.c layout differs from musl 1.2.4'
s = s.replace(a, 'f = __fopen_rb_ca(getenv("RESOLV_CONF") ? getenv("RESOLV_CONF") : "/etc/resolv.conf", &_f, _buf, sizeof _buf);')
open(p, 'w').write(s)
print('patched resolvconf.c')
