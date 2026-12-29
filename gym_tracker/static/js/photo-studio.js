/*
  The photo studio without its buttons: the picture, where the words go, dragging and pinching,
  the camera, and the finished file. photo-styles.js does the drawing.

  The website's photo pages (workout-photo.js) and the iPhone app (ios/App/Studio.bundle) each
  put their own controls around it, so a photo comes out the same in both.

  SpotStudio(canvas, shown, page) asks the page for what it needs, and says when something changes:

    options()    the style, shape, look, title and what to show, the way photo-styles.js takes them
    onWords()    whether dragging moves the words, or the photo behind them
    places       where each style's words were left last time
    kept(places) the words were let go of somewhere, so it's worth remembering
    changed()    the size is different, or there's something to put back
    touched()    a finger went down on the picture
    thumbs()     the small previews to draw, as canvases with their style in data-photo-thumb
    drawn()      the previews are done, for a page that wants to know
*/
window.SpotStudio = (canvas, shown, page) => {
  "use strict";

  let data = shown;
  const { SIZES, SIZE_RANGE, placeFor, load, render, forgetCamera } = window.SpotPhoto;

  // The photo is shrunk to this many pixels a side when it's opened: plenty for a
  // 1920-pixel story, and quick to redraw while you drag it around.
  const MOST = 2400;
  const MAX_ZOOM = 4;
  const LIVE_SCALE = 2 / 3; // smaller while the camera is on, so it keeps up

  const places = { ...page.places };
  let picture = null; // the photo or gym picture behind the stats
  let view = { zoom: 1, x: 0, y: 0 };
  let ready = false;
  let frame = 0;
  let thumbTimer = 0;
  let finished = null; // the last picture made for sharing, until something changes
  let moving = false; // while you're dragging or pinching
  let area = { x: 0, y: 0, w: 1, h: 1 }; // where the words are in the frame
  let live = null; // the camera, while it's on
  let facing = "environment";

  // ---------- Drawing ----------

  const styleNow = () => page.options().style;
  const placeNow = () => places[styleNow()] || placeFor(styleNow());
  const settings = () => ({ ...page.options(), place: placeNow(), quick: moving, view });

  function draw() {
    frame = 0;
    if (!ready || !picture || live) return;
    area = render(canvas, data, settings(), picture);
  }

  function drawThumbs() {
    if (!ready || !picture || live) return;
    const options = settings();
    // One at a time, so a slow phone stays responsive.
    const queue = [...page.thumbs()];
    window.clearTimeout(thumbTimer);
    const next = () => {
      const thumb = queue.shift();
      if (!thumb) {
        if (page.drawn) page.drawn();
        return;
      }
      render(thumb, data, { ...options, style: thumb.dataset.photoThumb, place: places[thumb.dataset.photoThumb], shape: "portrait" }, picture, 0.2);
      thumbTimer = window.setTimeout(next, 0);
    };
    next();
  }

  function redraw({ previews = true } = {}) {
    finished = null;
    if (!frame) frame = window.requestAnimationFrame(draw);
    if (previews) {
      window.clearTimeout(thumbTimer);
      thumbTimer = window.setTimeout(drawThumbs, 180);
    }
  }

  // Words to paste under the post, as apps ignore text sent along with a picture.
  function caption() {
    const options = settings();
    if (data.kind === "meal") {
      const foods = options.exercises ? data.foods.map((food) => food.name.toLowerCase()) : [];
      const listed = foods.length > 1 ? `${foods.slice(0, -1).join(", ")} and ${foods[foods.length - 1]}` : foods.join("");
      return `${options.title}${listed ? `: ${listed}` : ""}. ${data.kcal} calories, ${data.protein} g protein. Logged with Spot Me Bro.`;
    }
    const many = (number, word) => `${number} ${word}${number === 1 ? "" : "s"}`;
    const { top } = data;
    const records = options.records ? data.records : [];
    const parts = [`${options.title} done.`, `${many(data.sets, "set")}${options.minutes ? ` in ${many(options.minutes, "minute")}` : ""}.`];
    // The heaviest set, unless it's one of the records or the title already names the lift.
    if (!records.some((record) => record.name === top.name)) parts.push(`Top set: ${options.title === top.name ? "" : `${top.name.toLowerCase()} `}${top.best}.`);
    if (records.length) parts.push(`New PR: ${records.map((record) => `${record.name.toLowerCase()} ${record.best}`).join(", ")}.`);
    if (options.streak && data.streak) parts.push(`Day ${data.streak} of my streak.`);
    if (options.spotter) parts.push(`Spotted by ${options.spotter}.`);
    parts.push("Logged with Spot Me Bro.");
    return parts.join(" ");
  }

  // ---------- Pictures ----------

  async function read(file) {
    if ("createImageBitmap" in window) {
      try {
        return await createImageBitmap(file, { imageOrientation: "from-image" });
      } catch (error) {
        // Some browsers can't read every format this way; try the old way below.
      }
    }
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const image = new Image();
        image.onload = () => resolve(image);
        image.onerror = reject;
        image.src = reader.result;
      };
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  function shrink(image) {
    const width = image.naturalWidth || image.width;
    const height = image.naturalHeight || image.height;
    const scale = Math.min(1, MOST / Math.max(width, height));
    const small = document.createElement("canvas");
    small.width = Math.max(1, Math.round(width * scale));
    small.height = Math.max(1, Math.round(height * scale));
    const context = small.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.drawImage(image, 0, 0, small.width, small.height);
    if (image.close) image.close();
    return small;
  }

  function use(image) {
    picture = image;
    view = { zoom: 1, x: 0, y: 0 };
    page.changed();
    redraw();
  }

  // ---------- Moving and zooming ----------

  // Keeps the photo covering the frame, and stops the position running off past the edge.
  function settle() {
    if (!picture) return;
    const [w, h] = SIZES[page.options().shape] || SIZES.portrait;
    const scale = Math.max(w / picture.width, h / picture.height) * view.zoom;
    const roomX = Math.max(0, (picture.width * scale - w) / 2 / w);
    const roomY = Math.max(0, (picture.height * scale - h) / 2 / h);
    view.x = Math.max(-roomX, Math.min(roomX, view.x));
    view.y = Math.max(-roomY, Math.min(roomY, view.y));
  }

  // Three quarters of the words stay in the frame, so they can hang off a side but not get lost.
  function keepIn(place, dx, dy) {
    const limit = (at, size, step) => {
      const least = Math.min(-size * 0.25, 1 - size);
      const most = Math.max(1 - size * 0.75, 0);
      if (step < 0) return Math.min(0, Math.max(step, least - at));
      return Math.max(0, Math.min(step, most - at));
    };
    const x = limit(area.x, area.w, dx);
    const y = limit(area.y, area.h, dy);
    area.x += x;
    area.y += y;
    return { ...place, x: place.x + x, y: place.y + y };
  }

  function resizeWords(size) {
    const place = placeNow();
    const next = Math.max(SIZE_RANGE[0], Math.min(SIZE_RANGE[1], size));
    // Grows and shrinks around the middle of the words, so they stay under your fingers.
    const middle = [area.x + area.w / 2, area.y + area.h / 2];
    places[styleNow()] = { ...place, size: next };
    const camera = live ? { mirror: live.mirror } : null;
    area = render(canvas, data, { ...settings(), camera, quick: true }, live ? live.video : picture, live ? LIVE_SCALE : 1);
    places[styleNow()] = keepIn(places[styleNow()], middle[0] - (area.x + area.w / 2), middle[1] - (area.y + area.h / 2));
  }

  function zoomPhoto(next) {
    const before = view.zoom;
    view.zoom = Math.max(1, Math.min(MAX_ZOOM, next));
    view.x *= view.zoom / before;
    view.y *= view.zoom / before;
    settle();
  }

  function resize(size) {
    if (page.onWords()) resizeWords(size);
    else zoomPhoto(size);
    page.changed();
    redraw({ previews: false });
  }

  function move(dx, dy) {
    if (page.onWords()) {
      places[styleNow()] = keepIn(placeNow(), dx, dy);
    } else {
      view.x += dx;
      view.y += dy;
      settle();
    }
    page.changed();
    redraw({ previews: false });
  }

  function dropped() {
    moving = false;
    page.kept(places);
    redraw();
  }

  /** How big the words or the photo are, whichever you're moving, and whether they're where they started. */
  function size() {
    const words = page.onWords();
    const [least, most] = words ? SIZE_RANGE : [1, MAX_ZOOM];
    const usual = placeFor(styleNow());
    const place = placeNow();
    return {
      least,
      most,
      value: words ? place.size : view.zoom,
      usual: words ? ["size", "x", "y"].every((key) => Math.abs(place[key] - usual[key]) < 0.001) : view.zoom === 1 && !view.x && !view.y,
    };
  }

  window.SpotTouch(canvas, {
    start() {
      moving = true;
      page.touched();
    },
    move,
    zoom: (factor) => resize(size().value * factor),
    end: dropped,
  });

  // ---------- The camera ----------

  // The camera with the words already on it, so you can line them up before you take the photo.

  const stop = (stream) => stream.getTracks().forEach((track) => track.stop());

  async function startCamera(stage) {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { facingMode: facing, width: { ideal: 2560 }, height: { ideal: 1440 } },
    });
    const video = document.createElement("video");
    video.className = "studio__video";
    video.muted = true;
    video.playsInline = true;
    video.setAttribute("playsinline", "");
    video.srcObject = stream;
    stage.append(video); // iPhones only play a video that's on the page
    try {
      await video.play();
    } catch (error) {
      stop(stream);
      video.remove();
      throw error;
    }
    const [track] = stream.getVideoTracks();
    const side = track.getSettings ? track.getSettings().facingMode : "";
    // A laptop's camera doesn't say, but it faces you.
    return { stream, video, stage, mirror: side ? side === "user" : facing === "user" || !("ontouchstart" in window) };
  }

  function film(time) {
    if (!live) return;
    live.frame = window.requestAnimationFrame(film);
    if (time - live.last < 38 || !live.video.videoWidth || !ready) return; // about 25 a second
    live.last = time;
    area = render(canvas, data, { ...settings(), quick: true, view: {}, camera: { mirror: live.mirror } }, live.video, LIVE_SCALE);
  }

  /** Turns the camera on, with its video hidden in `stage`. Says how many cameras there are to switch between. */
  async function openCamera(stage) {
    live = { ...(await startCamera(stage)), last: 0, frame: 0 };
    live.frame = window.requestAnimationFrame(film);
    try {
      return (await navigator.mediaDevices.enumerateDevices()).filter((device) => device.kind === "videoinput").length;
    } catch (error) {
      return 1;
    }
  }

  function closeCamera() {
    if (!live) return;
    window.cancelAnimationFrame(live.frame);
    stop(live.stream);
    live.video.remove();
    live = null;
    forgetCamera();
    redraw();
  }

  /** The other camera. Goes back to this one if it won't open, and throws if neither will. */
  async function flipCamera() {
    const before = facing;
    facing = live.mirror ? "environment" : "user";
    stop(live.stream); // phones only open one camera at a time
    live.video.remove();
    try {
      Object.assign(live, await startCamera(live.stage));
    } catch (error) {
      facing = before;
      Object.assign(live, await startCamera(live.stage));
    }
  }

  /** Takes the photo and closes the camera. Nothing if there's no picture from it yet. */
  function shoot() {
    if (!live || !live.video.videoWidth) return false;
    const { video, mirror } = live;
    // Saved the way you saw it, so a selfie isn't flipped after you've lined it up.
    const photo = document.createElement("canvas");
    photo.width = video.videoWidth;
    photo.height = video.videoHeight;
    const pen = photo.getContext("2d");
    if (mirror) {
      pen.translate(photo.width, 0);
      pen.scale(-1, 1);
    }
    pen.drawImage(video, 0, 0);
    closeCamera();
    use(photo);
    return true;
  }

  // ---------- The finished picture ----------

  /** The picture at full size, as a JPEG. Kept until something changes. */
  async function make() {
    if (finished) return finished;
    if (frame) window.cancelAnimationFrame(frame);
    draw();
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.93));
    if (!blob) throw new Error("no picture");
    finished = blob;
    return blob;
  }

  const UPLOAD_WIDTH = 900;
  const UPLOAD_MOST = 200 * 1024; // bytes

  /** A smaller copy to send to friends in the app, squeezed harder until it's light enough. */
  async function toSend() {
    const small = document.createElement("canvas");
    small.width = UPLOAD_WIDTH;
    small.height = Math.round((UPLOAD_WIDTH * canvas.height) / canvas.width);
    const context = small.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.drawImage(canvas, 0, 0, small.width, small.height);
    let blob = null;
    for (let quality = 0.86; quality > 0.3; quality -= 0.08) {
      blob = await new Promise((resolve) => small.toBlob(resolve, "image/jpeg", quality));
      if (!blob) throw new Error("no picture");
      if (blob.size <= UPLOAD_MOST) break;
    }
    return blob;
  }

  return {
    load,
    /** Everything's loaded, so it can start drawing. */
    begin() {
      ready = true;
      redraw();
    },
    /** Another workout or meal, on the same photo. */
    show(next) {
      data = next;
      redraw();
    },
    redraw,
    settle,
    use,
    open: async (file) => use(shrink(await read(file))),
    shrink,
    caption,
    size,
    /** From a slider: keep calling it while it's dragged, then dropped() once it's let go. */
    resize(next) {
      moving = true;
      resize(next);
    },
    dropped,
    reset() {
      if (page.onWords()) delete places[styleNow()];
      else view = { zoom: 1, x: 0, y: 0 };
      page.changed();
      dropped();
    },
    openCamera,
    closeCamera,
    flipCamera,
    shoot,
    live: () => Boolean(live),
    make,
    toSend,
  };
};
