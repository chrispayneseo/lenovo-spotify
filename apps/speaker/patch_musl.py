#!/usr/bin/env python3
"""Patch a musl 1.2.4 source tree so 32-bit ARM binaries only use syscalls that Android 8.1's app seccomp filter allows.

Android's filter kills (SIGSYS) any syscall outside its allowlist and child processes inherit it. musl 1.2.x on 32-bit
ARM prefers the 64-bit-time syscalls (clock_gettime64, futex_time64, ppoll_time64, ...) and statx, which Android 8.1 does
not allow. musl only falls back to the classic syscalls when the newer ones are not defined at compile time, so this:
  1. removes those syscall numbers from arch/arm/bits/syscall.h.in (statx, rseq, *_time64, clone3, faccessat2, pidfd_*, ...)
  2. reimplements fstatat() on ARM with the classic fstatat64 syscall (no statx)
  3. drops the faccessat2 attempt in faccessat()
This changes which syscalls OUR program makes; it does not touch or bypass the filter on the device.
  python3 patch_musl.py /path/to/musl-1.2.4"""
import re, sys, os

root = sys.argv[1]

# 1) syscall numbers
p = os.path.join(root, 'arch/arm/bits/syscall.h.in')
s = open(p).read()
names = re.findall(r'^#define __NR_(\w+)', s, re.M)
EXPLICIT = {'statx', 'rseq', 'clone3', 'faccessat2', 'close_range', 'openat2', 'process_madvise', 'epoll_pwait2',
            'mount_setattr', 'memfd_secret', 'process_mrelease', 'futex_waitv', 'set_mempolicy_home_node',
            'clock_gettime64', 'clock_settime64', 'clock_adjtime64', 'timer_gettime64', 'timer_settime64',
            'timerfd_gettime64', 'timerfd_settime64'}
def bad(n):
    return n in EXPLICIT or n.endswith('_time64') or n.startswith('pidfd_') or n.startswith('landlock')
removed = [n for n in names if bad(n)]
for n in removed:
    s = re.sub(r'^#define __NR_%s\b.*\n' % n, '', s, flags=re.M)
open(p, 'w').write(s)
print('removed %d syscall numbers' % len(removed))

# 2) fstatat via fstatat64
p = os.path.join(root, 'src/stat/fstatat.c')
s = open(p).read()
new = '''
#if defined(__arm__) && !defined(SYS_statx)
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

# 3) faccessat2
p = os.path.join(root, 'src/unistd/faccessat.c')
s = open(p).read()
a = '''	if (flag) {
		int ret = __syscall(SYS_faccessat2, fd, filename, amode, flag);
		if (ret != -ENOSYS) return __syscall_ret(ret);
	}

'''
assert a in s, 'faccessat.c layout differs from musl 1.2.4'
open(p, 'w').write(s.replace(a, ''))
print('patched fstatat.c and faccessat.c')
