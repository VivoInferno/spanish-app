# Spanish app · iPhone widget (Scriptable)

A small 2×2 Home Screen widget: minutes practised today (ring toward your 15-minute goal), your day streak, and when your
progress last synced. Tapping it opens the app. It reads three numbers from your sync relay, nothing else.

## Install (about 3 minutes)
1. Install the free **Scriptable** app from the App Store.
2. In the Spanish app, make sure **Settings › Cloud sync** is connected in the Spanish app (the widget uses the same passcode).
3. Open Scriptable, tap **+** (top right) to make a new script. Tap its name at the top and call it **Spanish**.
4. Paste in the whole code from `SpanishWidget.js` and tap **Done**.
5. Tap the script's ▶ **Run** button once. Type your cloud-sync passcode when asked and tap **Save**. A preview of the widget appears.
6. Go to your Home Screen, press and hold an empty spot, tap **+**, choose **Scriptable**, pick the **small** widget, and tap **Add Widget**.
7. Press and hold the new widget › **Edit Widget** › set **Script** to **Spanish**. Leave "When Interacting" on **Open URL**.

Notes
- The passcode is stored in Scriptable's Keychain on your iPhone only. It is not in the script.
- Numbers update after each lesson syncs (the app syncs when you leave it). iOS refreshes widgets about every 15 minutes, so it can lag a little.
- Offline, the widget shows the last numbers it got and says "Offline".
- If the passcode ever changes, open Scriptable and run the script; it asks again.
