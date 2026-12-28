/*
  Dragging and pinching a picture: used by the photo pages and for cropping your profile picture.

  SpotTouch(element, { start, move, zoom, end }) calls move(dx, dy) with shares of the element's
  size, and zoom(factor) for a pinch, a mouse wheel, or the + and - keys.
*/
window.SpotTouch = (element, { start = () => {}, move, zoom, end = () => {} }) => {
  const fingers = new Map();
  let pinch = 0;
  let wheel = 0;
  const spread = () => {
    const [a, b] = [...fingers.values()];
    return Math.hypot(a.x - b.x, a.y - b.y);
  };

  element.style.touchAction = "none";
  element.addEventListener("pointerdown", (event) => {
    if (fingers.size > 1) return;
    try {
      element.setPointerCapture(event.pointerId);
    } catch (error) {
      // It still works while the finger stays on the picture.
    }
    fingers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (fingers.size === 2) pinch = spread();
    start();
  });
  element.addEventListener("pointermove", (event) => {
    const finger = fingers.get(event.pointerId);
    if (!finger) return;
    const box = element.getBoundingClientRect();
    const share = fingers.size;
    move((event.clientX - finger.x) / box.width / share, (event.clientY - finger.y) / box.height / share);
    finger.x = event.clientX;
    finger.y = event.clientY;
    if (share === 2 && pinch) {
      const now = spread();
      zoom(now / pinch);
      pinch = now;
    }
  });
  const lift = (event) => {
    if (!fingers.delete(event.pointerId)) return;
    pinch = 0;
    if (!fingers.size) end();
  };
  element.addEventListener("pointerup", lift);
  element.addEventListener("pointercancel", lift);
  element.addEventListener(
    "wheel",
    (event) => {
      event.preventDefault();
      zoom(Math.exp(-event.deltaY * 0.002));
      window.clearTimeout(wheel);
      wheel = window.setTimeout(end, 250);
    },
    { passive: false },
  );
  element.addEventListener("keydown", (event) => {
    const steps = { ArrowLeft: [-0.02, 0], ArrowRight: [0.02, 0], ArrowUp: [0, -0.02], ArrowDown: [0, 0.02] };
    if (steps[event.key]) move(...steps[event.key]);
    else if (event.key === "+" || event.key === "=") zoom(1.1);
    else if (event.key === "-") zoom(1 / 1.1);
    else return;
    event.preventDefault();
    end();
  });
};
