package com.chris.hello;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * Sets up the Stream Deck link from adb's shell only (the manifest requires DUMP, which only the shell holds):
 *   adb shell am broadcast -n com.chris.hello/.DeckReceiver --es mac personal --es prefix deckabc123... --es secret <64 hex>
 *   adb shell am broadcast -n com.chris.hello/.DeckReceiver --es mac work --es clear 1
 * The values come from each Mac's ~/.config/deck-agent/config.json (topic_prefix, secret); they are stored in the app's private
 * storage and never in the source or the log.
 */
public class DeckReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        try {
            String mac = i.getStringExtra("mac");
            if (i.getStringExtra("clear") != null) { Deck.clearMac(c, mac); Log.i("ClockDeck", "cleared " + mac); }
            else {
                String err = Deck.saveMac(c, mac, i.getStringExtra("prefix"), i.getStringExtra("secret"));
                if (err != null) { Log.w("ClockDeck", "bad deck broadcast: " + err); return; }
                Log.i("ClockDeck", "set " + mac);
            }
            Deck.reloadCurrent();
        } catch (Exception e) { Log.w("ClockDeck", "bad deck broadcast: " + e); }
    }
}
