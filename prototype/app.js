/* =====================================================================
   Doraemon AI Companion Robot — interactive digital prototype
   Face expression engine · AI chat · movement · live telemetry
   ===================================================================== */
"use strict";

/* ---------------- expression definitions ---------------- */
const EXPR = {
  happy:      { label: "Happy",      eyes: "open",     mouth: "smile"  },
  wink:       { label: "Wink",       eyes: "wink",     mouth: "smile"  },
  laugh:      { label: "Laugh",      eyes: "squint",   mouth: "laugh"  },
  surprised:  { label: "Surprised",  eyes: "wide",     mouth: "oh"     },
  sad:        { label: "Sad",        eyes: "droop",    mouth: "frown"  },
  angry:      { label: "Angry",      eyes: "angry",    mouth: "zigzag" },
  love:       { label: "Love",       eyes: "heart",    mouth: "smile"  },
  sleepy:     { label: "Sleepy",     eyes: "shut",     mouth: "pout"   },
  // internal states (not shown in the button grid)
  think:      { label: "Thinking",   eyes: "think",    mouth: "line"   },
  listen:     { label: "Listening",  eyes: "wide",     mouth: "oh"     },
};

const $ = (id) => document.getElementById(id);

const robotEl = $("robot");
const stage = $("stage");
const mouthEl = $("mouth");
const eyeL = $("eyeLMarks");
const eyeR = $("eyeRMarks");
const zzzEl = $("zzz");

let currentExpr = "happy";

/* ---------------- face renderer ---------------- */
function eyeMarkup(type, side) {
  const isRight = side === "R";
  const shut = (type === "wink" && isRight) || type === "shut" || type === "squint";

  if (type === "heart") {
    return `<path class="pupil" d="M0,9 C-11,1 -11,-8 -4.5,-8 C-1.5,-8 0,-5 0,-3.8 C0,-5 1.5,-8 4.5,-8 C11,-8 11,1 0,9 Z"
            fill="#ff4b6e" stroke="#c22b3a" stroke-width="2"/>`;
  }
  if (type === "angry") {
    const brow = isRight
      ? `<line x1="-17" y1="-15" x2="15" y2="-5" stroke="#10182b" stroke-width="5" stroke-linecap="round"/>`
      : `<line x1="17" y1="-15" x2="-15" y2="-5" stroke="#10182b" stroke-width="5" stroke-linecap="round"/>`;
    return brow + `<ellipse class="pupil" cx="0" cy="4" rx="9" ry="10" fill="#10182b"/>
                   <circle cx="3" cy="0" r="3" fill="#fff" opacity=".9"/>`;
  }
  if (type === "droop") {
    return `<path d="M-16,-7 Q0,3 16,-5" stroke="#10182b" stroke-width="4" fill="none" stroke-linecap="round"/>
           <ellipse class="pupil" cx="0" cy="6" rx="8" ry="9" fill="#10182b"/>
           <circle cx="2.6" cy="3" r="2.6" fill="#fff" opacity=".9"/>`;
  }
  if (type === "think") {
    return `<ellipse class="pupil" cx="-2" cy="-6" rx="9" ry="10" fill="#10182b"/>
           <circle cx="1" cy="-9" r="3" fill="#fff" opacity=".9"/>`;
  }
  if (type === "wide") {
    return `<circle class="pupil" cx="0" cy="1" r="6" fill="#10182b"/>
           <circle cx="2" cy="-1" r="2" fill="#fff"/>`;
  }
  if (shut) {
    // closed lids — happy squint arcs upward
    const d = type === "shut" ? "M-16,-1 Q0,13 16,-1" : "M-16,6 Q0,-11 16,6";
    return `<path d="${d}" stroke="#10182b" stroke-width="5" fill="none" stroke-linecap="round"/>`;
  }
  // default open eye (also used for wink's open side)
  return `<ellipse class="pupil" cx="0" cy="3" rx="9" ry="11" fill="#10182b"/>
          <circle cx="3.2" cy="-1" r="3.2" fill="#fff" opacity=".95"/>`;
}

function mouthMarkup(kind) {
  switch (kind) {
    case "smile":
      return `<path d="M-34,-6 Q0,32 34,-6" stroke="#10182b" stroke-width="5.5" fill="none" stroke-linecap="round"/>`;
    case "laugh":
      return `<path d="M-32,-10 C-26,36 26,36 32,-10 C20,-17 -20,-17 -32,-10 Z"
              fill="#8e2233" stroke="#10182b" stroke-width="4" stroke-linejoin="round"/>
             <path d="M-13,14 C-9,28 9,28 13,14 Z" fill="#ff8095"/>`;
    case "oh":
      return `<ellipse cx="0" cy="6" rx="14" ry="18" fill="none" stroke="#10182b" stroke-width="5.5"/>`;
    case "frown":
      return `<path d="M-30,14 Q0,-16 30,14" stroke="#10182b" stroke-width="5.5" fill="none" stroke-linecap="round"/>`;
    case "zigzag":
      return `<path d="M-32,4 L-16,-7 L0,5 L16,-7 L32,4" stroke="#10182b" stroke-width="5.5"
              fill="none" stroke-linecap="round" stroke-linejoin="round"/>`;
    case "pout":
      return `<path d="M-12,8 Q0,-2 12,8" stroke="#10182b" stroke-width="5" fill="none" stroke-linecap="round"/>`;
    case "line":
    default:
      return `<path d="M-13,4 Q0,9 13,4" stroke="#10182b" stroke-width="5" fill="none" stroke-linecap="round"/>`;
  }
}

function setExpression(name) {
  const e = EXPR[name] || EXPR.happy;
  currentExpr = name;
  eyeL.innerHTML = eyeMarkup(e.eyes, "L");
  eyeR.innerHTML = eyeMarkup(e.eyes, "R");
  mouthEl.innerHTML = mouthMarkup(e.mouth);
  zzzEl.setAttribute("opacity", e.eyes === "shut" ? "1" : "0");
  $("exprName").textContent = e.label;
  document.querySelectorAll("#exprGrid button").forEach((b) => {
    b.classList.toggle("active", b.dataset.expr === name);
  });
}

/* auto-blink while eyes are open */
setInterval(() => {
  const t = EXPR[currentExpr].eyes;
  if (t === "open" || t === "wink" || t === "think" || t === "wide") {
    robotEl.classList.add("blinking");
    setTimeout(() => robotEl.classList.remove("blinking"), 140);
  }
}, 3400);

document.querySelectorAll("#exprGrid button").forEach((btn) => {
  btn.addEventListener("click", () => {
    setExpression(btn.dataset.expr);
    state.exprLockUntil = Date.now() + 5000;
    botBubble(btn.dataset.expr === "sad" ? "I'm okay — let's keep building! 😊"
      : btn.dataset.expr === "angry" ? "Grrr! Just testing my angry face 😠"
      : btn.dataset.expr === "sleepy" ? "Zzz… powering down a little 😴"
      : `Switched to **${EXPR[btn.dataset.expr].label}** mode!`);
  });
});

/* ---------------- movement — self-balancing hoverboard base ---------------- */
const state = {
  x: 0.46, y: 0.55,          // normalized position
  dir: null,                 // 'up' | 'down' | 'left' | 'right'
  lean: 0, leanTarget: 0,
  moving: false,
  battery: 87,
  distance: 120,
  charging: false,
  dancing: false,
  speed: 3,
  blockedUntil: 0,
  exprLockUntil: 0,
};

const DIR_VEC = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };
const DIR_ANGLE = { up: 0, right: 90, down: 180, left: 270 };

function rects() {
  const s = stage.getBoundingClientRect();
  const o = $("obstacle").getBoundingClientRect();
  const d = $("dock").getBoundingClientRect();
  const hw = robotEl.offsetWidth / 2 + 4;    // robot half-size (unrotated)
  const hh = robotEl.offsetHeight / 2 + 4;
  return {
    w: s.width, h: s.height, hw, hh,
    ox: o.left - s.left + o.width / 2, oy: o.top - s.top + o.height / 2,
    orx: o.width / 2 + hw, ory: o.height / 2 + hh,   // + robot radius
    dx: d.left - s.left + d.width / 2, dy: d.top - s.top + d.height / 2,
    drx: d.width / 2 + hw * 0.6, dry: d.height / 2 + hh * 0.55,
  };
}

/* distance (cm) from robot edge to the nearest wall / obstacle edge */
function distCm(nx, ny) {
  const r = rects();
  if (!r.w || !r.h) return 120;        // stage not laid out yet
  const x = nx * r.w, y = ny * r.h;
  const scale = 120 / r.w;
  const wall = Math.min(x - r.hw, r.w - x - r.hw, y - r.hh, r.h - y - r.hh) * scale;
  const ddx = Math.max(Math.abs(x - r.ox) - r.orx, 0);
  const ddy = Math.max(Math.abs(y - r.oy) - r.ory, 0);
  const obs = Math.hypot(ddx, ddy) * scale;
  return Math.max(0, Math.min(Math.max(0, wall), obs));
}

let toastTimer = 0;
function toast(msg, kind) {
  const t = $("toast");
  t.textContent = msg;
  t.className = "toast show" + (kind === "info" ? " info" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2200);
}

function tryMove(dt) {
  if (!state.dir || state.dancing) return;
  const vec = DIR_VEC[state.dir];
  const speed = 25 + state.speed * 15;              // cm/s
  const r = rects();
  const cm = speed * dt;                            // cm this frame
  const dxPx = vec[0] * (cm / 120) * r.w;           // px this frame
  const dyPx = vec[1] * (cm / 120) * r.w;           // same cm→px scale
  const rawX = state.x * r.w + dxPx;
  const rawY = state.y * r.h + dyPx;
  const xPx = Math.min(r.w - r.hw, Math.max(r.hw, rawX));
  const yPx = Math.min(r.h - r.hh, Math.max(r.hh, rawY));
  const nx = xPx / r.w;
  const ny = yPx / r.h;
  const hitWall = xPx !== rawX || yPx !== rawY;     // tried to pass a boundary

  const cur = distCm(state.x, state.y);
  const nxt = distCm(nx, ny);
  const approaching = nxt < 10 && nxt < cur - 0.05; // VL53L0X auto-stop at 10 cm
  if (hitWall || approaching) {
    if (Date.now() > state.blockedUntil) {
      state.blockedUntil = Date.now() + 2400;
      toast("⚠️ Obstacle detected — auto-stopped", null);
      if (Date.now() > state.exprLockUntil) setExpression("surprised");
      $("distState").textContent = "Obstacle! Stopped";
      $("distCardVal").classList.add("warn");
    }
    return;
  }
  state.x = nx; state.y = ny;
}

function applyPose() {
  const lean = state.lean;
  robotEl.style.left = state.x * 100 + "%";
  robotEl.style.top = state.y * 100 + "%";
  robotEl.style.transform = `translate(-50%,-50%) rotate(${lean.toFixed(2)}deg)`;
}

/* dock charging */
function checkDock() {
  const r = rects();
  if (!r.w || !r.h) return;            // stage not laid out yet
  const x = state.x * r.w, y = state.y * r.h;
  const inside = Math.abs(x - r.dx) < r.drx && Math.abs(y - r.dy) < r.dry;
  if (inside && !state.charging) {
    state.charging = true;
    $("dock").classList.add("charging");
    toast("⚡ Charging — battery topping up", "info");
    setExpression("love");
  } else if (!inside && state.charging) {
    state.charging = false;
    $("dock").classList.remove("charging");
  }
}

/* main loop */
let lastT = performance.now();
let motorPhase = 0;
function loop(now) {
  const dt = Math.min(0.05, (now - lastT) / 1000);
  lastT = now;

  tryMove(dt);

  // lean toward travel direction
  state.leanTarget = state.dir === "right" ? 8 : state.dir === "left" ? -8 : 0;
  state.lean += (state.leanTarget - state.lean) * Math.min(1, dt * 10);
  applyPose();

  // state flags
  const moving = !!state.dir && !state.dancing;
  if (moving !== state.moving) {
    state.moving = moving;
    robotEl.classList.toggle("moving", moving);
    $("moveState").textContent = moving ? "Moving" : state.charging ? "Charging" : "Idle";
    $("motorState").textContent = moving ? "Drive" : "Stop";
  }

  // telemetry
  state.distance = distCm(state.x, state.y);
  const dcm = Math.round(state.distance);
  $("distVal").textContent = dcm;
  $("distCardVal").textContent = dcm + " cm";
  $("distVal").classList.toggle("warn", dcm < 25);
  const dPct = Math.min(100, (dcm / 50) * 100);
  $("distBar").style.width = dPct + "%";
  $("distCardBar").style.width = dPct + "%";
  if (dcm > 12) {
    $("distState").textContent = dcm > 30 ? "Clear path" : "Getting close";
    $("distCardVal").classList.remove("warn");
  }

  // battery
  if (moving) state.battery = Math.max(5, state.battery - dt * 0.12);
  if (state.charging) state.battery = Math.min(100, state.battery + dt * 1.6);
  const pct = Math.round(state.battery);
  $("batPct").textContent = pct + "%";
  $("batMini").textContent = pct;
  $("batBar").style.width = pct + "%";
  $("batVolt").textContent = (5.6 + 2.8 * (state.battery / 100)).toFixed(2) + " V";

  // motors pwm
  motorPhase += dt;
  if (moving) {
    const wob = Math.sin(motorPhase * 9) * 6;
    $("pwmL").style.width = Math.min(100, 42 + state.speed * 8 + wob) + "%";
    $("pwmR").style.width = Math.min(100, 44 + state.speed * 8 - wob) + "%";
  } else {
    $("pwmL").style.width = "0%";
    $("pwmR").style.width = "0%";
  }

  // imu wobble
  if (Math.random() < dt * 3) {
    const tilt = (Math.random() * 2 - 1) * 2.4;
    $("imuTilt").textContent = (tilt >= 0 ? "+" : "") + tilt.toFixed(1) + "°";
  }

  checkDock();
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);

/* ---------------- input: dpad / keyboard ---------------- */
const heldDirs = new Set();
function setDir(dir, on) {
  if (state.dancing) return;
  if (on) heldDirs.add(dir); else heldDirs.delete(dir);
  state.dir = heldDirs.size ? Array.from(heldDirs).pop() : null;
  document.querySelectorAll(".dpad [data-dir]").forEach((b) =>
    b.classList.toggle("held", heldDirs.has(b.dataset.dir)));
}
function dirFromKey(k) {
  return ({ w: "up", arrowup: "up", s: "down", arrowdown: "down",
            a: "left", arrowleft: "left", d: "right", arrowright: "right" })[k];
}

document.querySelectorAll(".dpad [data-dir]").forEach((btn) => {
  const dir = btn.dataset.dir;
  const down = (e) => { e.preventDefault(); setDir(dir, true); };
  const up = () => setDir(dir, false);
  btn.addEventListener("pointerdown", down);
  btn.addEventListener("pointerup", up);
  btn.addEventListener("pointerleave", up);
  btn.addEventListener("pointercancel", up);
});

window.addEventListener("keydown", (e) => {
  const t = e.target;
  if (t && typeof t.matches === "function" && t.matches("input, textarea")) return;
  const dir = dirFromKey(String(e.key || "").toLowerCase());
  if (dir) { e.preventDefault(); setDir(dir, true); }
});
window.addEventListener("keyup", (e) => {
  const dir = dirFromKey(e.key.toLowerCase());
  if (dir) setDir(dir, false);
});

$("speed").addEventListener("input", (e) => {
  state.speed = +e.target.value;
  $("speedVal").textContent = e.target.value;
});

$("danceBtn").addEventListener("click", () => {
  if (state.dancing) return;
  state.dancing = true;
  state.dir = null;
  heldDirs.clear();
  document.querySelectorAll(".dpad [data-dir]").forEach((b) => b.classList.remove("held"));
  robotEl.classList.add("dancing");
  setExpression("love");
  toast("💃 Dance mode!", "info");
  setTimeout(() => {
    robotEl.classList.remove("dancing");
    state.dancing = false;
    setExpression("happy");
  }, 1500);
});

/* =====================================================================
   AI CHAT — keyword brain (simulates the cloud AI pipeline)
   ===================================================================== */
const messagesEl = $("messages");

function addBubble(kind, html) {
  const wrap = document.createElement("div");
  wrap.className = "msg " + kind;
  wrap.innerHTML = `<div class="avatar">${kind === "bot" ? "🤖" : "🧑"}</div>
                    <div class="bubble">${html}</div>`;
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return wrap;
}

function botBubble(text) {
  addBubble("bot", text.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\n/g, "<br>"));
}

function botSay(text, expr) {
  return new Promise((resolve) => {
    const typing = document.createElement("div");
    typing.className = "msg bot";
    typing.innerHTML = `<div class="avatar">🤖</div>
      <div class="bubble"><span class="typing"><i></i><i></i><i></i></span></div>`;
    messagesEl.appendChild(typing);
    messagesEl.scrollTop = messagesEl.scrollHeight;

    if (Date.now() > state.exprLockUntil) setExpression("think");
    const delay = 550 + Math.min(1600, text.length * 9);
    setTimeout(() => {
      typing.remove();
      botBubble(text);
      if (expr && Date.now() > state.exprLockUntil) setExpression(expr);
      speak(text);
      resolve();
    }, delay);
  });
}

const BRAIN = [
  { re: /\b(hi|hello|hey|greetings|namaste)\b/i,
    expr: "happy",
    reply: "Hello! 🤖 I'm your **Doraemon AI Companion Robot** — talk, learn, assist, move. Ask me anything about my design, components, or how I work!" },

  { re: /(who are you|your name|introduce|about you|what are you(?!r))/i,
    expr: "wink",
    reply: "I'm a **30 cm AI companion robot** inspired by Doraemon — a full-colour LED face, a hidden HD camera, a microphone, and a self-balancing hoverboard base. Built on an **ESP32-S3**, I chat, help with programming, and move around your room!" },

  { re: /(component|parts|hardware|esp32|what.*made of|spec)/i,
    expr: "happy",
    reply: "My key components:\n• **ESP32-S3** main controller\n• **1.8–2.8″ round IPS display** (my face)\n• **HD micro camera** — only the lens shows\n• **INMP441** microphone + **3W speaker** with amp\n• **TB6612FNG** motor driver + **DC motors with encoders**\n• **VL53L0X** laser distance sensor\n• **7.4V Li-ion** battery (2S)" },

  { re: /(how do you work|how it works|pipeline|process|work\?)/i,
    expr: "think",
    reply: "Four simple steps: **Voice Input** (INMP441 mic) → **AI Processing** (ESP32 + cloud, OpenAI/Gemini) → **Response** (I speak and animate my LED face) → **Action** (I move or assist on my hoverboard base)." },

  { re: /(build|make you|construct|steps|diy|assemble)/i,
    expr: "happy",
    reply: "Build me in **5 steps**: 1) Prepare the compact Doraemon shell. 2) Install electronics — ESP32, display, sensors, speaker. 3) Place the camera at the top. 4) Integrate AI (voice + chatbot). 5) Test and fine-tune every feature." },

  { re: /(move|drive|walk|go forward|mobility|hoverboard|wheel|balanc)/i,
    expr: "happy",
    reply: "I glide on a **self-balancing hoverboard base** with compact wheels and motor encoders. Use the movement pad (or WASD) to drive me — I auto-stop when my **VL53L0X** sensor sees an obstacle under 10 cm." },

  { re: /(battery|charge|power|voltage)/i,
    expr: "happy",
    reply: () => `I run on a **7.4V Li-ion (2S)** pack. Right now I'm at **${Math.round(state.battery)}%** (${(5.6 + 2.8 * state.battery / 100).toFixed(2)}V). Drive me to the 🔌 dock in the stage and I'll top up!` },

  { re: /(camera|see|vision|watch|photo)/i,
    expr: "surprised",
    reply: "My **HD micro camera** sits in a mount on top of my head — only the lens is visible. It powers emotion recognition, obstacle awareness, and visual chat. My recommended upgrade: a **Full HD** sensor!" },

  { re: /(emotion|express|face|feeling|mood|smile)/i,
    expr: "love",
    reply: "My full-colour LED face shows **8 expressions**: Happy, Wink, Laugh, Surprised, Sad, Angry, Love and Sleepy — tap them on the right to change my mood! Emotion recognition lets me mirror *your* feelings too." },

  { re: /(upgrade|improve|future|next version)/i,
    expr: "think",
    reply: "My roadmap: **Full HD camera**, **local + cloud AI**, **gesture & touch sensors**, **longer battery life**, and **smart-home integration** so I can control your lights and fans!" },

  { re: /(feature|what can you do|ability|capabilit)/i,
    expr: "happy",
    reply: "My final features: **smart conversations, programming help, emotion recognition, obstacle detection, self-balancing movement**, and an interactive friendly design. Talk · Learn · Assist · Move!" },

  { re: /(doraemon|cartoon|anime|robot cat)/i,
    expr: "wink",
    reply: "Yes — I'm inspired by **Doraemon**, the robot cat from the future! Blue body, red collar, golden bell, and a pocket full of gadgets… minus the 4D pocket, plus an ESP32 😄" },

  { re: /(joke|funny|laugh)/i,
    expr: "laugh",
    reply: "Why did the robot go to school? **To improve its byte!** 😆 …Get it? Byte? I'll work on my comedy routines in the next firmware update." },

  { re: /(love you|cute|adorable|pretty)/i,
    expr: "love",
    reply: "Aww, you're my favourite human! 💙 Sending a heart-eyes face straight to my LED display!" },

  { re: /(\bsad\b|unhappy|sorry|my bad)/i,
    expr: "sad",
    reply: "Hey, it's okay 💙 Even robots have off days. Wanna see my happy face instead? 😊" },

  { re: /(bye|goodbye|see you|good night|sleep)/i,
    expr: "sleepy",
    reply: "Goodbye, friend! I'll be here — just press the power and I'll wake right up. Zzz… 😴" },

  { re: /(help|stuck|problem|issue)/i,
    expr: "think",
    reply: "I can help! Try asking about my **components**, **how I work**, **build steps**, **movement**, **battery**, or **upgrades** — or just chat with me like a friend." },
];

function thinkReply(text) {
  for (const item of BRAIN) if (item.re.test(text)) return item;
  return {
    expr: "surprised",
    reply: "Interesting! I'm a prototype, so my brain is still growing 🌱 Try asking: **What are your components?**, **How do you work?**, **How do I build you?** or **What are your features?**",
  };
}

async function handleUser(text) {
  const safe = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  addBubble("user", safe);
  state.battery = Math.max(5, state.battery - 0.2);
  const item = thinkReply(text);
  const reply = typeof item.reply === "function" ? item.reply() : item.reply;
  await botSay(reply, item.expr);
}

$("chatForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = $("chatInput");
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  handleUser(text);
});

document.querySelectorAll("#chips button").forEach((b) => {
  b.addEventListener("click", () => handleUser(b.textContent));
});

/* ---------------- speech out ---------------- */
const voiceToggle = $("voiceToggle");
let voiceSupported = "speechSynthesis" in window;
if (!voiceSupported) {
  voiceToggle.checked = false;
  voiceToggle.disabled = true;
  $("voiceNote").textContent = "(not supported in this browser)";
}
let talkTimer = 0;
let speakToken = 0;
function speak(text) {
  const st = $("spkState");
  if (!voiceToggle.checked || !voiceSupported) {
    st.textContent = "Standby";
    robotEl.classList.remove("talking");
    return;
  }
  try {
    speechSynthesis.cancel();
    const clean = text.replace(/\*/g, "").replace(/[^\x20-\x7E\n]+/g, " ").trim();
    const u = new SpeechSynthesisUtterance(clean);
    u.rate = 1.05;
    u.pitch = 1.15;
    const token = ++speakToken;
    const done = () => {
      if (token !== speakToken) return;   // a newer reply took over
      robotEl.classList.remove("talking");
      st.textContent = "Standby";
    };
    u.onstart = () => {
      if (token !== speakToken) return;
      robotEl.classList.add("talking");
      st.textContent = "Speaking";
    };
    u.onend = done;
    u.onerror = done;
    speechSynthesis.speak(u);
    // fallback stop in case onend never fires
    clearTimeout(talkTimer);
    talkTimer = setTimeout(done, clean.length * 90 + 2500);
  } catch (e) {
    st.textContent = "Standby";
  }
}

/* ---------------- speech in (mic) ---------------- */
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const micBtn = $("micBtn");
let rec = null;

if (!SR) {
  micBtn.title = "Voice input needs Chrome/Edge";
  micBtn.addEventListener("click", () => toast("Voice input needs Chrome or Edge", "info"));
} else {
  rec = new SR();
  rec.lang = "en-US";
  rec.interimResults = true;
  rec.continuous = false;

  rec.onresult = (e) => {
    let final = "";
    for (const r of e.results) if (r.isFinal) final += r[0].transcript;
    if (final) $("chatInput").value = final;
  };
  rec.onend = () => {
    micBtn.classList.remove("listening");
    if (Date.now() > state.exprLockUntil) setExpression("happy");
    $("micState").textContent = "Ready";
    const v = $("chatInput").value.trim();
    if (v) { $("chatInput").value = ""; handleUser(v); }
  };
  rec.onerror = () => {
    micBtn.classList.remove("listening");
    $("micState").textContent = "Ready";
    toast("Mic error — check permissions", null);
  };

  micBtn.addEventListener("click", () => {
    if (micBtn.classList.contains("listening")) { rec.stop(); return; }
    try {
      rec.start();
      micBtn.classList.add("listening");
      setExpression("listen");
      state.exprLockUntil = Date.now() + 8000;
      $("micState").textContent = "Listening";
      toast("🎤 Listening…", "info");
    } catch (e) { /* already started */ }
  });
}

/* ---------------- boot ---------------- */
setExpression("happy");
applyPose();

setTimeout(() => {
  addBubble("bot",
    "Hello! 👋 I'm your <b>Doraemon AI Companion Robot</b> prototype. " +
    "Try my <b>8 LED expressions</b>, drive me with the pad, or ask me about my components and build guide!");
}, 500);

window.addEventListener("resize", applyPose);
