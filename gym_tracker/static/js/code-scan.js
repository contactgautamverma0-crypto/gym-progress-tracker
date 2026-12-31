/*
  Scanning a friend's code inside the app. The picture never leaves the phone. Only a code made by this
  website opens anything, and it opens the page that asks if you want to be friends.
*/
(() => {
  "use strict";

  const root = document.querySelector("[data-code-scan]");
  const reader = window.ZXingWASM;
  if (!root || !reader) return;
  const video = root.querySelector("[data-code-video]");
  const status = root.querySelector("[data-code-status]");
  const retry = root.querySelector("[data-code-retry]");
  const LOOK_EVERY = 150; // ms
  const canvas = document.createElement("canvas");
  const pen = canvas.getContext("2d", { willReadFrequently: true });
  let stream = null;
  let timer = 0;
  let found = false;

  reader.prepareZXingModule({ overrides: { locateFile: (path, prefix) => (path.endsWith(".wasm") ? root.dataset.reader : prefix + path) } });

  const say = (words) => { if (status.textContent !== words) status.textContent = words; };

  async function read(source, thorough) {
    const codes = await reader.readBarcodes(source, { formats: ["QRCode"], tryHarder: thorough, tryRotate: true, maxNumberOfSymbols: 1 });
    return codes.length ? codes[0].text : "";
  }

  // Where a code leads, if it's one of ours.
  function open(text) {
    let address = null;
    try {
      address = new URL(text);
    } catch (error) {
      address = null;
    }
    if (!address || address.origin !== window.location.origin) {
      say("That isn't a Spot Me Bro code.");
    } else if (!/^\/join\/[\w-]{8,64}$/.test(address.pathname)) {
      say("That's the code for the website. Ask for their Add me code.");
    } else {
      found = true;
      navigator.vibrate?.(40);
      say("Got it");
      stop();
      window.location.assign(address.pathname);
    }
  }

  async function look() {
    if (!stream || found) return;
    if (video.videoWidth && !document.hidden) {
      const scale = Math.min(1, 1000 / video.videoWidth);
      canvas.width = Math.round(video.videoWidth * scale);
      canvas.height = Math.round(video.videoHeight * scale);
      pen.drawImage(video, 0, 0, canvas.width, canvas.height);
      try {
        const text = await read(pen.getImageData(0, 0, canvas.width, canvas.height), false);
        if (text) open(text);
      } catch (error) {
        stop();
        say("The scanner didn't load. Check your signal and try again.");
        retry.hidden = false;
        return;
      }
    }
    if (!found) timer = window.setTimeout(look, LOOK_EVERY);
  }

  function stop() {
    window.clearTimeout(timer);
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    video.hidden = true;
    root.classList.remove("is-live");
  }

  async function start() {
    stop();
    found = false;
    retry.hidden = true;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: "environment", width: { ideal: 1280 } } });
      video.srcObject = stream;
      video.hidden = false;
      await video.play();
      root.classList.add("is-live");
      say("Point it at their code");
      look();
    } catch (error) {
      stop();
      say("The camera isn't available. Use a picture of the code.");
      retry.hidden = false;
    }
  }

  retry.addEventListener("click", start);
  root.querySelector("[data-code-photo]").addEventListener("change", async (event) => {
    const [file] = event.target.files;
    event.target.value = "";
    if (!file) return;
    try {
      const text = await read(file, true);
      if (text) open(text);
      else say("There's no code to read in that picture.");
    } catch (error) {
      say("That picture couldn't be read. Try another.");
    }
  });
  window.addEventListener("pagehide", stop);
  window.addEventListener("pageshow", (event) => { if (event.persisted) start(); });
  start();
})();
