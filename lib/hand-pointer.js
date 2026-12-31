// Lets hands operate an ordinary page: a cursor per hand, pinch to click or drag,
// two fingers to scroll. Events made by script are not "trusted", so the browser
// will not open file dialogs or fullscreen from them.
export function handPointer(input, { onGrab } = {}) {
  const style = document.createElement('style');
  style.textContent = `.hand-cursor{position:fixed;left:0;top:0;width:26px;height:26px;margin:-13px;border:3px solid #ffcb8e;
    border-radius:50%;pointer-events:none;z-index:2147483647;box-shadow:0 0 10px #0008}
    .hand-cursor.grab{width:16px;height:16px;margin:-8px;background:#8aead6;border-color:#8aead6}
    .hand-hover{outline:3px solid #8aead6;outline-offset:3px}`;
  document.head.append(style);
  const states = new Map();
  const state = hand => {
    let s = states.get(hand.id);
    if (!s) {
      s = { cursor: document.body.appendChild(document.createElement('div')), target: null, hover: null };
      s.cursor.className = 'hand-cursor';
      states.set(hand.id, s);
    }
    return s;
  };
  const fire = (target, type, hand, x, y) => target.dispatchEvent(new PointerEvent(type, {
    bubbles: true, cancelable: true, composed: true, clientX: x, clientY: y,
    pointerId: 100 + hand.id, pointerType: 'touch', isPrimary: true,
    button: type === 'pointermove' ? -1 : 0, buttons: type === 'pointerup' ? 0 : 1 }));
  const clickable = el => el?.closest('button,a[href],input,select,label,summary,[role=button],[data-hand]');
  const scroller = el => {
    for (; el; el = el.parentElement) {
      if (el.scrollHeight > el.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(el).overflowY)) return el;
    }
    return document.scrollingElement;
  };

  input.on('move', hand => {
    const s = state(hand), x = hand.x * (innerWidth - 1), y = hand.y * (innerHeight - 1);
    s.cursor.style.transform = `translate(${x}px,${y}px)`;
    s.cursor.classList.toggle('grab', hand.grabbing);
    const under = document.elementFromPoint(x, y);
    const hover = clickable(under);
    if (hover !== s.hover) {
      s.hover?.classList.remove('hand-hover');
      hover?.classList.add('hand-hover');
      s.hover = hover;
    }
    if (hand.grabbing && s.target) fire(s.target, 'pointermove', hand, x, y);
    else if (hand.pose === 'two' && under) scroller(under).scrollBy(0, -hand.dy * innerHeight * 2.5);
  });
  input.on('grabstart', hand => {
    const s = state(hand), x = hand.x * (innerWidth - 1), y = hand.y * (innerHeight - 1);
    s.target = document.elementFromPoint(x, y);
    if (!s.target) return;
    onGrab?.(hand, s.target);
    fire(s.target, 'pointerdown', hand, x, y);
  });
  input.on('grabend', (hand, event) => {
    const s = state(hand), x = hand.x * (innerWidth - 1), y = hand.y * (innerHeight - 1);
    if (!s.target) return;
    const target = s.target;
    s.target = null;
    fire(target, event.lost ? 'pointercancel' : 'pointerup', hand, x, y);
    // A click needs the hand to let go over the same control; losing the hand never clicks.
    const pressed = clickable(target);
    if (!event.lost && pressed && clickable(document.elementFromPoint(x, y)) === pressed) pressed.click();
  });
  input.on('lost', hand => {
    const s = states.get(hand.id);
    s?.cursor.remove();
    s?.hover?.classList.remove('hand-hover');
    states.delete(hand.id);
  });
}
