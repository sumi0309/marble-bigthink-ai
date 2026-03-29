from flask import Flask, jsonify, send_from_directory, request, Response
import os, sys, time, subprocess, threading
import pyautogui

pyautogui.FAILSAFE = False
pyautogui.PAUSE    = 0          # remove built-in delay between calls

app = Flask(__name__, static_folder='.')

SW, SH = pyautogui.size()
MARBLE = {
    'x':  0,
    'y':  0,
    'w':  int(SW * 0.75),
    'h':  SH,
    'cx': int(SW * 0.375),
    'cy': SH // 2,
}

def find_chrome():
    candidates = [
        r'C:\Program Files\Google\Chrome\Application\chrome.exe',
        r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
        r'C:\Users\{}\AppData\Local\Google\Chrome\Application\chrome.exe'.format(os.environ.get('USERNAME', '')),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None

CHROME = find_chrome()

WORLDS = {
    'hub':      { 'marble_id': '4219df7b-4511-4bea-889f-e3a6efb9da47', 'account':'A', 'name':'UMD Campus Hub',                    'emoji':'🏛️', 'keywords':['hub','home','campus','main','return','start'] },
    'smith':    { 'marble_id': '232df92b-8c7d-4bd6-803e-2280be078a12', 'account':'A', 'name':'Testudo at Smith School',           'emoji':'💼', 'keywords':['smith','business','robert','robert smith'] },
    'xfinity':  { 'marble_id': '2db370d5-3bfb-464a-910c-8d874785a82a', 'account':'B', 'name':'Testudo at Xfinity Center',        'emoji':'🏟️', 'keywords':['xfinity','arena','stadium','comcast'] },
    'stamp':    { 'marble_id': '5cfc2e12-e583-4547-9911-6daf1f9ec123', 'account':'B', 'name':'Testudo at Stamp Student Union',   'emoji':'🏫', 'keywords':['stamp','student union','adele','union'] },
    'mckeldin': { 'marble_id': '352b5781-e581-4973-b1e9-8a094fe273d3', 'account':'B', 'name':'Testudo at McKeldin Library',      'emoji':'📚', 'keywords':['mckeldin','library','mck','mckeldon'] },
    'gossett':  { 'marble_id': 'dd1c518e-7956-437f-9c20-9732866a0a67', 'account':'B', 'name':'Testudo at Gossett Football House','emoji':'🏈', 'keywords':['gossett','football','goossett','gossit'] },
    'riggs':    { 'marble_id': '1f35009d-bfeb-4062-a84e-50358a77e10c', 'account':'B', 'name':'Testudo at Riggs Alumni Center',   'emoji':'🎓', 'keywords':['riggs','alumni','alumni center'] },
}

marble_proc = None
is_dragging = False
drag_lock   = threading.Lock()


@app.route('/api/worlds')
def get_worlds():
    result = {}
    for key, w in WORLDS.items():
        result[key] = { **w, 'marble_url': f'https://marble.worldlabs.ai/world/{w["marble_id"]}' }
    return jsonify(result)


def click_marble_center(delay=0):
    """Click the Marble window center to focus its WebGL canvas."""
    if delay > 0:
        time.sleep(delay)
    cx, cy = MARBLE['cx'], MARBLE['cy']
    try:
        # Move mouse there slowly so OS registers the window focus change
        pyautogui.moveTo(cx, cy, duration=0.3)
        time.sleep(0.2)
        # Click once to focus the Chrome window itself
        pyautogui.click(cx, cy)
        time.sleep(0.5)
        # Click again to focus the WebGL canvas inside it
        pyautogui.click(cx, cy)
        time.sleep(0.3)
        # One more — Marble sometimes needs 3 clicks to activate drag mode
        pyautogui.click(cx, cy)
        time.sleep(0.2)
        print(f'  ✓ Clicked Marble canvas at ({cx}, {cy}) x3')
    except Exception as e:
        print(f'  ✗ Click error: {e}')


@app.route('/api/open-world', methods=['POST'])
def open_world():
    global marble_proc, is_dragging

    data = request.get_json(silent=True) or {}
    key  = data.get('world', '')
    if key not in WORLDS:
        return jsonify({'error': 'unknown world'}), 404

    # Release mouse if dragging
    with drag_lock:
        if is_dragging:
            try: pyautogui.mouseUp(button='left')
            except: pass
            is_dragging = False

    url = f'https://marble.worldlabs.ai/world/{WORLDS[key]["marble_id"]}'

    # Kill previous Chrome window
    if marble_proc:
        try: marble_proc.terminate()
        except: pass
        time.sleep(0.5)

    # Launch Chrome positioned on left 75% of screen
    if CHROME:
        marble_proc = subprocess.Popen([
            CHROME,
            f'--window-position={MARBLE["x"]},{MARBLE["y"]}',
            f'--window-size={MARBLE["w"]},{MARBLE["h"]}',
            '--new-window',
            '--disable-extensions',
            '--disable-popup-blocking',
            url
        ])
        print(f'  ✓ Chrome opened: {url}')
    else:
        import webbrowser
        webbrowser.open_new(url)

    # Click marble center in background thread so API returns immediately
    # 3.5s gives Chrome time to load the page
    t = threading.Thread(target=click_marble_center, args=(3.5,), daemon=True)
    t.start()

    return jsonify({'marble_region': MARBLE, 'url': url})


@app.route('/api/click-marble', methods=['POST'])
def click_marble():
    """Re-focus — called when user clicks Activate Head Tracking button."""
    cx, cy = MARBLE['cx'], MARBLE['cy']
    try:
        # Move mouse to marble center, triple click to ensure canvas focus
        pyautogui.moveTo(cx, cy, duration=0.2)
        time.sleep(0.15)
        pyautogui.click(cx, cy)
        time.sleep(0.3)
        pyautogui.click(cx, cy)
        time.sleep(0.3)
        pyautogui.click(cx, cy)
        time.sleep(0.2)
        print(f'  ✓ Re-focused Marble at ({cx}, {cy})')
    except Exception as e:
        print(f'  ✗ Re-focus error: {e}')
    return '', 204


@app.route('/api/head-move', methods=['POST'])
def head_move():
    global is_dragging

    data   = request.get_json(silent=True) or {}
    dx     = float(data.get('dx', 0))
    dy     = float(data.get('dy', 0))
    moving = abs(dx) > 0.5 or abs(dy) > 0.5

    mx, my = pyautogui.position()
    in_region = (MARBLE['x'] <= mx <= MARBLE['x'] + MARBLE['w'] and
                 MARBLE['y'] <= my <= MARBLE['y'] + MARBLE['h'])

    with drag_lock:
        try:
            if moving:
                # Pull mouse back if it drifted outside Marble window
                if not in_region:
                    pyautogui.moveTo(MARBLE['cx'], MARBLE['cy'], duration=0)
                    time.sleep(0.02)

                # Press and HOLD on first movement — keep held across all frames
                if not is_dragging:
                    pyautogui.mouseDown(button='left')
                    is_dragging = True
                    time.sleep(0.02)  # brief pause so Marble registers the press

                # Move while button stays held
                pyautogui.moveRel(int(dx), int(dy), duration=0)

            else:
                # No movement — release the held button
                if is_dragging:
                    pyautogui.mouseUp(button='left')
                    is_dragging = False

        except Exception as e:
            print(f'head-move error: {e}')
            try:
                pyautogui.mouseUp(button='left')
            except:
                pass
            is_dragging = False

    return '', 204


@app.route('/api/close-world', methods=['POST'])
def close_world():
    global marble_proc, is_dragging

    with drag_lock:
        if is_dragging:
            try: pyautogui.mouseUp(button='left')
            except: pass
            is_dragging = False

    if marble_proc:
        try: marble_proc.terminate()
        except: pass
        marble_proc = None

    return '', 204


@app.route('/', defaults={'path': 'index.html'})
@app.route('/<path:path>')
def serve(path):
    return send_from_directory('.', path)


if __name__ == '__main__':
    print(f'\n🐢  Testudo Tours — http://localhost:3000')
    print(f'   Screen: {SW}×{SH}')
    print(f'   Marble window: {MARBLE["w"]}×{MARBLE["h"]} (left 75%)')
    print(f'   Marble center click target: ({MARBLE["cx"]}, {MARBLE["cy"]})')
    print(f'   Chrome: {"✓ " + CHROME if CHROME else "✗ not found"}')
    print(f'\n   IMPORTANT: Keep your Testudo Tours sidebar on the RIGHT side of screen\n')
    app.run(debug=False, port=3000, threaded=True)