/*
  The iPhone app's side of the photo studio. The buttons are the app's own, in PhotoView.swift. This passes
  what they say on to photo-studio.js, the same one the website uses, and tells the app what changed.
*/
(() => {
  "use strict";

  const canvas = document.getElementById("photo");
  const tell = (name, value = null) => window.webkit.messageHandlers.studio.postMessage({ name, value });

  let data = null; // the workout or the meal
  let options = {}; // what the app's buttons are set to
  let onWords = true;
  let thumbs = [];
  let studio = null;
  let written = "";

  function follow() {
    tell("size", studio.size());
    const now = studio.caption();
    if (now !== written) tell("caption", now);
    written = now;
  }

  function shape() {
    const [w, h] = window.SpotPhoto.SIZES[options.shape] || window.SpotPhoto.SIZES.portrait;
    document.documentElement.style.setProperty("--ratio", String(w / h));
  }

  function make(places) {
    return window.SpotStudio(canvas, data, {
      options: () => ({ ...options, look: options.look || undefined, title: options.title.trim() || data.title, spotter: options.spotter.trim() }),
      onWords: () => onWords,
      places,
      kept: (now) => tell("places", now),
      changed: () => tell("size", studio.size()),
      touched: () => tell("touched"),
      thumbs: () => thumbs,
      drawn: () => tell("thumbs", Object.fromEntries(thumbs.map((thumb) => [thumb.dataset.photoThumb, thumb.toDataURL("image/jpeg", 0.85)]))),
    });
  }

  function base64(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(",") + 1));
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });
  }

  window.app = {
    /** Shows a workout or a meal, keeping the photo that's behind it. */
    async open(next, chosen, styles, places) {
      data = next;
      options = chosen;
      thumbs = styles.map((style) => {
        const thumb = document.createElement("canvas");
        thumb.dataset.photoThumb = style;
        return thumb;
      });
      shape();
      if (studio) {
        studio.show(data);
      } else {
        studio = make(places);
        await Promise.all([studio.load({ brand: "brand.svg", body: "body.svg" }), this.picture("gym-rack.webp", false)]);
        studio.begin();
        document.body.classList.add("is-ready");
      }
      follow();
    },

    set(chosen) {
      // The previews all have their own style, and the same shape, so those don't change them.
      const before = JSON.stringify({ ...options, style: "", shape: "" });
      const same = before === JSON.stringify({ ...chosen, style: "", shape: "" });
      options = chosen;
      shape();
      studio.settle();
      studio.redraw({ previews: !same });
      follow();
    },

    async picture(url, yours) {
      const image = new Image();
      image.src = url;
      await image.decode();
      studio.use(yours ? studio.shrink(image) : image);
    },

    moves(words) {
      onWords = words;
      tell("size", studio.size());
    },
    resize: (size) => studio.resize(size),
    dropped: () => studio.dropped(),
    reset: () => studio.reset(),

    camera: () => studio.openCamera(document.body),
    closeCamera: () => studio.closeCamera(),
    flip: () => studio.flipCamera(),
    shoot: () => studio.shoot(),

    /** The finished picture, and a smaller one to share in the app. */
    finished: async () => base64(await studio.make()),
    async small() {
      await studio.make();
      return base64(await studio.toSend());
    },
  };
  tell("ready");
})();
