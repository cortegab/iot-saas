/* Shared content and components for the three multi-page site demos
 * (D photo-led, E industry hub, F role-first). Plain browser script: defines
 * window.IOD. Every point from the redesign brief is designed ONCE here (the
 * sandbox, the safety chart, the journey, integrations, deployment, role
 * pages, contact); the demos differ in site structure, navigation, home page
 * and photo treatment only.
 *
 * Facts follow docs/SCOPE.md: what is built is "Works today"; what needs your
 * own firmware says so; what isn't built yet is "Planned". Prices are a draft
 * (no billing exists yet). Photos: CC0 / public domain / CC BY(-SA), credited
 * on the #credits page of every demo. */
(function () {
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const fmt = (v, d = 1) => (v == null ? "—" : v.toFixed(d).replace("-", "−"));

  // ---- Photos -------------------------------------------------------------
  const photos = {
    "greenhouse-wide": { src: "img/greenhouse-wide.jpg", alt: "Rows of lettuce growing in a long greenhouse tunnel, three people talking at the far end" },
    greenhouse: { src: "img/greenhouse.jpg", alt: "A grower in a straw hat walking between rows of kale in a greenhouse" },
    pumps: { src: "img/pumps.jpg", alt: "A row of blue water pumps and pipes in a pump station, an operator at the control panel" },
    "cold-room": { src: "img/cold-room-inside.jpg", alt: "Inside a small walk-in cold room: boxes of tomatoes on a bench, shelving and the cooling unit on the wall" },
    machines: { src: "img/machines.jpg", alt: "A milling cutter machining a metal part, surrounded by chips" },
    livestock: { src: "img/livestock.jpg", alt: "Dairy cows feeding in a long open barn" },
    poultry: { src: "img/poultry.jpg", alt: "A farm worker checking feed between rows of poultry cages" },
    water: { src: "img/water.jpg", alt: "Aerial view of a water treatment plant with two round clarifier basins" },
    installer: { src: "img/installer.jpg", alt: "An installer in a hard hat and safety vest working on solar panels on a roof" },
    developer: { src: "img/developer.jpg", alt: "An ESP32 board on a breadboard next to a USB power meter" },
  };
  const credits = [
    ["greenhouse-wide", "USDA (USDAgov on Flickr)", "Public domain", "https://www.flickr.com/photos/41284017@N08/44937873722"],
    ["greenhouse", "U.S. Department of Agriculture, via rawpixel", "CC0 1.0", "https://www.rawpixel.com/image/8735060"],
    ["pumps", "USDA (USDAgov on Flickr)", "Public domain", "https://www.flickr.com/photos/41284017@N08/17047828068"],
    ["cold-room", "Dwight Sipler, Wikimedia Commons", "CC BY 2.0", "https://commons.wikimedia.org/wiki/File:Walk-in_cooler_(3894648278).jpg"],
    ["machines", "rawpixel", "CC0 1.0", "https://www.rawpixel.com/image/5943482"],
    ["livestock", "U.S. Embassy New Zealand, via rawpixel", "CC0 1.0", "https://www.rawpixel.com/image/8752676"],
    ["poultry", "African Union Mission in Somalia, via rawpixel", "CC0 1.0", "https://www.rawpixel.com/image/3372972"],
    ["water", "Vraj Acharya, WELL Labs, Wikimedia Commons", "CC BY-SA 4.0", "https://commons.wikimedia.org/wiki/File:Doddabommasandra_Lake_STP_Bengaluru_sewage_treatment_plant_aerial_view_India.jpg"],
    ["installer", "Destin Bavibidila Mario, Wikimedia Commons", "CC0", "https://commons.wikimedia.org/wiki/File:Destin_Bavibidila_Mario_installing_solar_panels_in_Kinshasa_DRC.jpg"],
    ["developer", "King of Pwnt, Wikimedia Commons", "CC0", "https://commons.wikimedia.org/wiki/File:ESP32_SH1106_Power-Meter_01.jpg"],
  ];
  const img = (key, cls = "", extra = "") => `<img class="${cls}" src="${photos[key].src}" alt="${esc(photos[key].alt)}" loading="lazy" ${extra}>`;

  // ---- Content ------------------------------------------------------------
  const hero = {
    eyebrow: "Monitoring and automation for real equipment",
    lines: ["Your sensors report.", "Your rules decide.", "Your equipment responds."],
    lead: "IO Driven connects your sensors and machines, checks every reading the moment it arrives, and reacts in under two seconds: it turns on a fan, stops a pump or sends you an alert.",
    stats: [["Reading to response", "< 2 s", "usually under half a second"], ["Devices on one server", "500–1,000", "no cluster to look after"], ["Sign-up to first reading", "10 min", "flash a board from the browser"], ["Where it runs", "Cloud or yours", "same devices, same app"]],
  };

  const businesses = [
    { id: "greenhouses", photo: "greenhouse-wide", tag: "Agriculture", title: "Greenhouses", try: "greenhouse",
      problem: "Temperature and humidity swing through the day, and a fan left on a timer is either too late or too early.",
      solution: "Fans, vents, misting and irrigation follow the readings, bay by bay.",
      benefit: "Less walking the rows to check, and the same response at 3 a.m. as at noon.",
      measures: ["Air temperature", "Humidity", "Soil moisture", "Light"], controls: ["Fans", "Vents", "Misting valves"],
      rule: "When temperature is above 30 °C for 10 s, turn the fan on. Turn it off below 28 °C." },
    { id: "tanks", photo: "pumps", tag: "Water", title: "Tanks and pumps", try: "tank",
      problem: "A pump that runs dry burns out; a tank that overflows wastes water and floods the room.",
      solution: "Level, pressure and flow are watched continuously; pumps stop and alerts go out when a limit is reached.",
      benefit: "Problems are caught before they damage equipment, with the history to show what happened.",
      measures: ["Water level", "Pressure", "Flow pulses"], controls: ["Pumps", "Valves"],
      rule: "When the tank is below 20 %, stop the pump. Start it again once it's back above 30 %." },
    { id: "cold-rooms", photo: "cold-room", tag: "Food", title: "Cold rooms", try: "coldroom",
      problem: "A door left open or a compressor that stops can spoil a room's stock overnight.",
      solution: "Temperature and door state are watched; the right people are alerted on their phones.",
      benefit: "You hear about it in minutes, with a temperature record for every hour.",
      measures: ["Temperature (up to four probes)", "Door contact", "Compressor state"], controls: ["Alarm siren", "Phone and email alerts"],
      rule: "When the room is warmer than −15 °C for 2 min, sound the alarm and alert the shift." },
    { id: "machines", photo: "machines", tag: "Industry", title: "Machines and lines", try: "line",
      problem: "Machine conditions live on separate panels, and nobody sees a drift until something breaks.",
      solution: "Vibration, current, counts and run state from supported sensors and equipment land in one place.",
      benefit: "Maintenance sees trends early and gets an email the moment a limit is crossed.",
      measures: ["Vibration", "Current", "Part counts", "Run state"], controls: ["Stop relay", "Stack light"],
      rule: "When vibration stays above 1.5 g for 10 s, stop the line and email maintenance. A person restarts it after checking." },
    { id: "livestock", photo: "livestock", photo2: "poultry", tag: "Livestock", title: "Barns and poultry houses",
      problem: "Heat, air and water for animals need attention around the clock, including nights and weekends.",
      solution: "Ventilation and heaters follow the readings; water supply and air quality are watched.",
      benefit: "An alert reaches someone the moment a reading leaves its range, not at the morning round.",
      measures: ["Temperature", "Water supply", "Air quality (analog sensor)"], controls: ["Ventilation", "Heaters"],
      rule: "When it drops below 18 °C, turn the heater on until it's back above 20 °C." },
    { id: "water", photo: "water", tag: "Utilities", title: "Water treatment",
      problem: "Dosing and pumping depend on pH and flow that change with every hour of the day.",
      solution: "Dosing pumps and valves follow pH and flow, and every command is confirmed by the device.",
      benefit: "Steadier treatment, and a record of every action for the operator's log.",
      measures: ["pH (analog sensor)", "Flow", "Levels"], controls: ["Dosing pumps", "Valves"],
      rule: "When pH is above 7.8 for 30 s, run the dosing pump until it's back under 7.4." },
  ];

  const steps = [
    { name: "Sense", body: "A device reports a measurement or state: temperature, tank level, door open or closed.",
      visual: `<span class="jv-chip"><i class="dot st-online"></i>Bay 2 · <b class="num">31.2 °C</b></span>`,
      tech: "MQTT over TLS to an EMQX broker. Each device has its own credential, stored hashed, and can only publish to its own topics. HTTP is available as a fallback." },
    { name: "Decide", body: "IO Driven checks the reading against your rules the moment it arrives.",
      visual: `<span class="jv-rule">above <b>30 °C</b> for <b>10 s</b> <i class="ok">✓</i></span>`,
      tech: "Rules are held in memory and evaluated before anything is written to the database. No polling and no scheduled jobs sit between a reading and the decision." },
    { name: "Act", body: "When the rule says so, it sends a command to the equipment or a notification to people.",
      visual: `<span class="jv-chip jv-cmd">Fan 1 → <b>ON</b></span>`,
      tech: "Commands go out with QoS 1 and an expiry time, and the intended state is kept by the broker, so a device that was offline catches up when it reconnects." },
    { name: "Confirm", body: "The device confirms it did it, and the event is recorded in the history and on dashboards.",
      visual: `<span class="jv-chip"><i class="dot st-online"></i>Fan 1 confirmed · <span class="num">14:02:15</span></span>`,
      tech: "History goes to TimescaleDB in batches on a separate path, with 1-minute and 1-hour rollups for charts and retention enforced in the database." },
  ];

  const roles = {
    sites: { id: "sites", short: "Site teams", nav: "I manage a facility", photo: "greenhouse",
      title: "See your site at a glance. Let the routine run itself.",
      lead: "You look after a greenhouse, a plant or a building and want to know what's happening without becoming an IT expert.",
      points: [["Dashboards and phone alerts", "Every reading on one screen, and a push notification when something needs you."], ["Rules written as sentences", "“When the bay is above 30 °C for 10 s, turn the fan on.” Pick a recipe and adjust the numbers."], ["Simple view", "Just your areas, readings and on/off buttons, in everyday words."]],
      day: [["06:30", "Morning check: all six bays in range on the dashboard."], ["13:48", "Bay 2 passes 30 °C and stays there. The fan turns on by itself."], ["15:10", "Back under 28 °C. Fan off. Both moments are in the history."], ["22:15", "Cold room door open for 5 minutes. The night shift gets a push alert."], ["22:17", "Door closed. The alert clears on its own."]],
      cta: ["Create a workspace", "Try a rule first"] },
    integrators: { id: "integrators", short: "Integrators", nav: "I install automation systems", photo: "installer",
      title: "You set it up. Your client just uses it.",
      lead: "Most automation projects are installed by one person and lived with by another. IO Driven separates those two jobs without running two products.",
      points: [["A workspace per client", "Each client's devices, rules and people are kept apart. Switch between clients from one account."], ["Simple view and scene buttons", "Clients see readings and switches in everyday words, plus buttons like “Start irrigation” or “Night mode”."], ["Remote support", "Device health, restart reasons and failed deliveries show you what went wrong before you drive out."], ["Their data where they need it", "Shared cloud for small sites, a dedicated instance for a security review, or on-premise."]],
      project: [["Create the client's workspace", "Invite the client as a viewer or admin."], ["Install and flash the boards", "From the browser; Wi-Fi set from a phone with a QR code."], ["Write the rules and scenes", "Start from recipes; every rule has the three safeguards."], ["Hand over Simple view", "No templates, topics or credentials on the client's screen."], ["Support remotely", "Health, faults and history, from your own login."]],
      cta: ["Talk to an automation specialist", "See the integrations"] },
    developers: { id: "developers", short: "Developers", nav: "I build software and devices", photo: "developer",
      title: "A small, stable contract. Everything else is handled.",
      lead: "You build your own hardware or connect IO Driven to other software. The platform takes care of the broker, rules, history and dashboards.",
      blocks: [
        ["Device contract", "MQTT over TLS, one credential per device, each device limited to its own topics.", `{tenant}/{device}/{metric}        telemetry
{tenant}/{device}/cmd/{actuator}  command (QoS 1)
{tenant}/{device}/state/{actuator} desired state (retained)
{tenant}/{device}/ack/{actuator}  acknowledgement
{tenant}/{device}/status          health (retained, Last Will)`],
        ["Payloads", "Small JSON. Timestamps are optional: the server stamps its own time if absent.", `→ {"value": 27.4, "timestamp": 1770001111}
← {"value": true, "issued_at": 1770001111,
   "ttl": 30, "command_id": "uuid"}`],
        ["REST API and webhooks", "API keys with Viewer or Admin scope and an expiry. Webhooks are signed (HMAC) and carry the event, device and value.", `GET /devices
POST /rules
X-IOD-Signature: sha256=…`],
        ["Ready-made firmware", "Prebuilt firmware for five ESP32 boards, installed from the browser, with over-the-air updates signed by IO Driven.", `ESP32 · ESP32-C3 · ESP32-S3
ESP32-C6 · ESP32-S2`],
      ],
      cta: ["View developer documentation", "Create a workspace"] },
  };

  // Integrations, grouped by how familiar the visitor is with the hardware.
  const integrations = [
    { title: "Ready-made devices", plain: "Buy a supported board, install our firmware from the browser, describe the wiring. No code.",
      items: [["ESP32 boards (5 families)", "native", "Browser install, Bluetooth Wi-Fi setup"], ["Temperature, humidity, level, motion", "native", "DHT22, DS18B20, HC-SR04, MPU6050"], ["Relays, PWM and servos", "native", "Fans, pumps, dosing, dampers"], ["Any 0–3.3 V analog sensor", "native", "pH, pressure, light"]] },
    { title: "Your own devices", plain: "If you write firmware, speak our topics and your device is a first-class citizen.",
      items: [["Custom firmware", "contract", "MQTT over TLS"], ["Gateways and PLCs over HTTP", "contract", "REST ingest as a fallback"], ["Generated Arduino sketch", "native", "A starting point per device"]] },
    { title: "Existing industrial equipment", plain: "A small edge connector on your network translates and forwards. Nothing is opened to the internet.",
      items: [["Modbus RTU/TCP", "planned", "Edge connector, e.g. on a Raspberry Pi"], ["OPC UA servers", "planned", "Edge connector, kept on your network"], ["Shelly, Tasmota", "planned", "Edge connector translating their MQTT"]] },
    { title: "Software", plain: "Send events where your team already works, or build on the API.",
      items: [["Webhooks", "native", "Signed (HMAC)"], ["REST API and API keys", "native", "Viewer or Admin, with expiry"], ["Email alerts", "native", ""], ["Android app with push", "native", "iOS later"]] },
  ];
  const statusWords = { native: "Works today", contract: "Your firmware", planned: "Planned" };

  const deployment = {
    cols: [["Shared cloud", "hosted by IO Driven"], ["Dedicated cloud", "run by IO Driven, just for you"], ["On-premise", "run by your team"]],
    rows: [
      ["Who runs the servers", "IO Driven", "IO Driven", "Your team, on one Linux server with Docker"],
      ["Updates", "Automatic", "Scheduled with you", "You install new versions"],
      ["Backups", "Handled for you", "Handled for you", "Yours, with our restore guide"],
      ["Where data lives", "IO Driven's server, isolated per workspace", "Your own database and broker", "Inside your network"],
      ["Good for", "Getting started the same day", "Security and compliance reviews", "Sites that can't send data out"],
    ],
    note: "Same app, same firmware, same devices in all three. Devices move between them without being re-flashed.",
  };

  const plans = [
    { name: "Free", price: "0", per: "forever", devices: "2 devices + 3 simulated", points: ["7 days of history", "Rules, dashboards, email alerts"] },
    { name: "Maker", price: "9", per: "per month", devices: "10 devices", points: ["30 days of history", "Webhooks and API", "Android app"] },
    { name: "Pro", price: "49", per: "per month", devices: "50 devices", points: ["90 days of history", "5 members, roles"], featured: true },
    { name: "Integrator", price: "199", per: "per month", devices: "250 devices", points: ["A workspace per client", "Simple view and scene buttons"] },
  ];

  const faq = [
    ["Do I need to know how to program?", "No. For supported ESP32 boards you install ready-made firmware from the browser, and rules are built from recipes and plain sentences."],
    ["What happens if the internet drops at the site?", "A device that's offline can't receive commands, and no system can change that. When it reconnects it gets the latest intended state, and commands that are too old expire instead of running late."],
    ["Is the demo connected to anything?", "No. The Try it page is a simulation that runs in your browser. Nothing in it reaches a real device."],
    ["How is one customer's data kept from another's?", "Every row is tagged with its workspace and protected by row-level security in the database, so even a bug in a query can't show another workspace's data."],
  ];

  // ---- Small renderers ----------------------------------------------------
  const statusChip = (s) => `<span class="status ${s}">${statusWords[s]}</span>`;
  const icon = {
    arrow: `<svg class="ic" viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg>`,
    fan: (on) => `<svg class="fan ${on ? "on" : ""}" viewBox="-30 -30 60 60" aria-hidden="true"><circle r="27" class="fan-ring"/><g class="fan-blades">${[0, 120, 240].map((a) => `<path transform="rotate(${a})" d="M0 0 C7 -7 7 -20 0 -24 C-7 -20 -7 -7 0 0Z"/>`).join("")}</g><circle r="4" class="fan-hub"/></svg>`,
    pump: (on) => `<svg class="fan ${on ? "on" : ""}" viewBox="-30 -30 60 60" aria-hidden="true"><circle r="27" class="fan-ring"/><g class="fan-blades">${[0, 90, 180, 270].map((a) => `<path transform="rotate(${a})" d="M0 0 L5 -22 L-5 -22Z"/>`).join("")}</g><circle r="5" class="fan-hub"/></svg>`,
    gear: (on) => `<svg class="fan ${on ? "on" : ""}" viewBox="-30 -30 60 60" aria-hidden="true"><circle r="27" class="fan-ring"/><g class="fan-blades"><path fill-rule="evenodd" d="M0 -15A15 15 0 1 1 0 15A15 15 0 1 1 0 -15ZM0 -6A6 6 0 1 0 0 6A6 6 0 1 0 0 -6Z"/>${[0, 45, 90, 135, 180, 225, 270, 315].map((a) => `<path transform="rotate(${a})" d="M-3.5 -21h7v8h-7z"/>`).join("")}</g></svg>`,
    bell: (on) => `<svg class="bell ${on ? "on" : ""}" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 16V11a6 6 0 1 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/></svg>`,
  };

  function journeyHTML() {
    return `<div class="journey" data-journey>
      <div class="journey-track" aria-hidden="true"><span class="journey-pulse"></span></div>
      <ol class="journey-steps">${steps.map((s, i) => `
        <li class="jstep" data-step="${i}">
          <button type="button" class="jstep-head" aria-pressed="${i === 0}"><span class="jstep-n">${i + 1}</span><span class="jstep-name">${s.name}</span></button>
          <div class="jstep-visual">${s.visual}</div>
          <p>${s.body}</p>
          <details class="tech"><summary>Technical details</summary><p>${s.tech}</p></details>
        </li>`).join("")}</ol>
      <p class="journey-foot">One example all the way through: a greenhouse bay, its temperature sensor and Fan 1.</p>
    </div>`;
  }
  function mountJourney(root) {
    const el = root.querySelector("[data-journey]");
    if (!el) return;
    const items = [...el.querySelectorAll(".jstep")];
    let i = 0, timer = null;
    const set = (n) => {
      i = n;
      items.forEach((it, k) => { it.classList.toggle("on", k === n); it.classList.toggle("done", k < n); it.querySelector(".jstep-head").setAttribute("aria-pressed", k === n); });
      el.style.setProperty("--progress", `${(n / (items.length - 1)) * 100}%`);
    };
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const play = () => { if (!reduce) timer = setInterval(() => set((i + 1) % items.length), 2200); };
    items.forEach((it, k) => it.querySelector(".jstep-head").addEventListener("click", () => { clearInterval(timer); set(k); }));
    set(0); play();
    return () => clearInterval(timer);
  }

  // Safety: one noisy series, three switchable safeguards, a switch count.
  const SAFE_N = 120;
  const safeSeries = Array.from({ length: SAFE_N }, (_, i) => 26 + 5.2 * Math.sin((Math.PI * i) / (SAFE_N - 1)) + 0.95 * Math.sin(i * 1.7) + 0.55 * Math.sin(i * 0.63 + 1));
  function simulateSafety({ hold, hyst, interval }) {
    const ON = 30, OFF = hyst ? 28 : 30, HOLD = hold ? 4 : 1, GAP = interval ? 30 : 0;
    let on = false, held = 0, last = -1e9, switches = 0; const spans = []; let start = 0;
    safeSeries.forEach((v, i) => {
      if (!on) {
        held = v > ON ? held + 1 : 0;
        if (held >= HOLD && i - last >= GAP) { on = true; last = i; start = i; switches++; }
      } else if (v < OFF) { on = false; held = 0; spans.push([start, i]); switches++; }
    });
    if (on) spans.push([start, SAFE_N - 1]);
    return { spans, switches };
  }
  function safetyHTML() {
    return `<div class="safety" data-safety>
      <div class="safety-controls" role="group" aria-label="Safeguards">
        ${[["hold", "Hold time", "must stay above 30 °C for a few seconds"], ["hyst", "Hysteresis", "turns off only below 28 °C"], ["interval", "Minimum interval", "at most one start per half minute"]].map(([k, t, d]) => `
          <label class="sg"><input type="checkbox" data-k="${k}" checked><span class="sg-box" aria-hidden="true"></span><span><b>${t}</b><small>${d}</small></span></label>`).join("")}
      </div>
      <div class="safety-chart"><svg viewBox="0 0 600 190" role="img" aria-label="A noisy temperature line around 30 °C, with the periods the fan is on shaded"></svg></div>
      <p class="safety-count" aria-live="polite"></p>
      <p class="safety-unknown"><i class="dot st-unknown"></i>If a sensor goes quiet, nothing switches. Missing data is treated as “unknown”, never as “all clear”.</p>
    </div>`;
  }
  function mountSafety(root) {
    const el = root.querySelector("[data-safety]");
    if (!el) return;
    const svg = el.querySelector("svg"), count = el.querySelector(".safety-count");
    const W = 600, H = 190, y = (v) => H - 34 - ((v - 24) / 10) * (H - 50), x = (i) => (i / (SAFE_N - 1)) * W;
    const draw = () => {
      const opt = Object.fromEntries([...el.querySelectorAll("input")].map((c) => [c.dataset.k, c.checked]));
      const { spans, switches } = simulateSafety(opt);
      const path = safeSeries.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join(" ");
      svg.innerHTML = `
        ${spans.map(([a, b]) => `<rect class="sf-span" x="${x(a)}" y="8" width="${Math.max(2, x(b) - x(a))}" height="${H - 42}" rx="4"/>`).join("")}
        <line class="sf-on" x1="0" x2="${W}" y1="${y(30)}" y2="${y(30)}"/><text class="sf-lbl" x="${W - 6}" y="${y(30) - 6}" text-anchor="end">30 °C on</text>
        ${opt.hyst ? `<line class="sf-off" x1="0" x2="${W}" y1="${y(28)}" y2="${y(28)}"/><text class="sf-lbl" x="${W - 6}" y="${y(28) + 15}" text-anchor="end">28 °C off</text>` : ""}
        <path class="sf-line" d="${path}"/>
        ${spans.map(([a, b]) => `<rect class="sf-bar" x="${x(a)}" y="${H - 22}" width="${Math.max(2, x(b) - x(a))}" height="12" rx="3"/>`).join("")}
        <text class="sf-lbl" x="0" y="${H - 26}">fan</text>`;
      const cycles = Math.ceil(switches / 2);
      count.innerHTML = `<b class="num">${switches}</b> switches · ${cycles} on/off cycle${cycles === 1 ? "" : "s"} in a few minutes${switches > 4 ? " <span class=\"warn\">— that wears a relay out</span>" : ""}`;
    };
    el.addEventListener("change", draw); draw();
  }

  function integrationsHTML() {
    return `<div class="integ">${integrations.map((g) => `
      <section class="integ-group">
        <h3>${g.title}</h3><p class="integ-plain">${g.plain}</p>
        <ul>${g.items.map(([n, s, note]) => `<li><span class="integ-name">${n}${note ? `<small>${note}</small>` : ""}</span>${statusChip(s)}</li>`).join("")}</ul>
      </section>`).join("")}</div>
      <p class="legend">${Object.keys(statusWords).map(statusChip).join("")} <span>“Planned” means not built yet. Ask us before you plan a project around it.</span></p>`;
  }

  function deploymentHTML() {
    return `<div class="deploy-wrap"><table class="deploy">
      <thead><tr><th scope="col"><span class="sr-only">Question</span></th>${deployment.cols.map(([n, s]) => `<th scope="col">${n}<small>${s}</small></th>`).join("")}</tr></thead>
      <tbody>${deployment.rows.map(([q, ...v]) => `<tr><th scope="row">${q}</th>${v.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></div><p class="deploy-note">${deployment.note}</p>`;
  }

  function plansHTML() {
    return `<p class="draft-note">Draft prices · billing isn't live yet</p>
      <div class="plans">${plans.map((p) => `<div class="plan${p.featured ? " featured" : ""}"><h3>${p.name}</h3><p class="plan-price"><b class="num">$${p.price}</b> <small>${p.per}</small></p><p class="plan-dev">${p.devices}</p><ul>${p.points.map((x) => `<li>${x}</li>`).join("")}</ul></div>`).join("")}</div>`;
  }

  function contactHTML() {
    return `<form class="contact" data-contact novalidate>
      <div class="contact-intro"><h3>Talk to an automation specialist</h3>
        <p>Tell us about your site. We reply <b>within one working day</b> by email, usually to suggest a short call.</p>
        <ul class="contact-next"><li>Your sites and what runs there</li><li>Roughly how many devices</li><li>Equipment you already have (PLCs, Modbus, OPC UA…)</li></ul></div>
      <div class="contact-fields">
        <label>Name<input name="name" autocomplete="name" required></label>
        <label>Work email<input name="email" type="email" autocomplete="email" required></label>
        <label>Company or site<input name="company" required></label>
        <label>Devices, roughly<select name="size"><option>Fewer than 100</option><option>100 to 500</option><option>500 to 1,000</option><option>More than 1,000</option></select></label>
        <label class="wide">Anything else<textarea name="else" rows="3" placeholder="Sites, equipment, network constraints"></textarea></label>
        <div class="wide row"><button class="btn btn-primary" type="submit">Send</button><span class="contact-msg" role="status"></span></div>
      </div></form>`;
  }
  function mountContact(root) {
    root.querySelectorAll("[data-contact]").forEach((f) => f.addEventListener("submit", (e) => {
      e.preventDefault();
      const miss = [...f.querySelectorAll("[required]")].find((i) => !i.value.trim());
      f.querySelector(".contact-msg").textContent = miss ? `Fill in “${miss.parentElement.firstChild.textContent.trim()}”.` : "Demo only: nothing was sent.";
      if (miss) miss.focus();
    }));
  }

  function faqHTML() {
    return `<div class="faq-list">${faq.map(([q, a], i) => `<details${i ? "" : " open"}><summary>${q}</summary><div>${a}</div></details>`).join("")}</div>`;
  }

  function creditsHTML() {
    return `<ul class="credits">${credits.map(([k, who, lic, url]) => `<li>${img(k, "credit-thumb")}<span><b>${esc(photos[k].alt)}</b><br>${esc(who)} · ${lic} · <a href="${url}" rel="noopener">source</a></span></li>`).join("")}</ul>`;
  }

  // Role page body: the same design in every demo (the demo supplies the frame).
  function roleHTML(id, links) {
    const r = roles[id];
    const head = `<header class="role-hero">${img(r.photo, "role-photo")}<div class="role-hero-text"><p class="eyebrow">For ${r.short.toLowerCase()}</p><h1>${r.title}</h1><p class="lead">${r.lead}</p>
      <div class="row"><a class="btn btn-cta btn-lg" href="${links[0]}">${r.cta[0]}</a><a class="btn btn-ghost btn-lg" href="${links[1]}">${r.cta[1]}</a></div></div></header>`;
    let body = "";
    if (r.points) body += `<div class="role-points">${r.points.map(([t, d]) => `<div><h3>${t}</h3><p>${d}</p></div>`).join("")}</div>`;
    if (r.day) body += `<h2 class="h3">A day with IO Driven</h2><ol class="timeline">${r.day.map(([t, d]) => `<li><time class="num">${t}</time><p>${d}</p></li>`).join("")}</ol>`;
    if (r.project) body += `<h2 class="h3">How a project goes</h2><ol class="project">${r.project.map(([t, d], i) => `<li><span class="jstep-n">${i + 1}</span><div><b>${t}</b><p>${d}</p></div></li>`).join("")}</ol>`;
    if (r.blocks) body += `<div class="dev-blocks">${r.blocks.map(([t, d, code]) => `<div class="dev-block"><h3>${t}</h3><p>${d}</p><pre class="code">${esc(code)}</pre></div>`).join("")}</div>`;
    return head + `<div class="inner role-body">${body}</div>`;
  }

  // ---- The sandbox (Try it) -----------------------------------------------
  const scenarios = {
    greenhouse: { title: "Greenhouse fan", photo: "greenhouse-wide", metric: "Temperature", unit: "°C", d: 1, min: 20, max: 38, dir: "above", on: 30, reset: 28, hold: 5, interval: 20, view: [23, 35],
      out: "Fan", outIcon: "fan", act: [true, "turn the fan on"], clear: [false, "turn it off"], start: 27,
      event: ["Sunny spell", "The sun comes out: the bay heats up fast."],
      drift(v, out, s) { const target = (out ? 25 : 32.5) + (s.boost > 0 ? 5 : 0); return v + (target - v) * 0.07; } },
    tank: { title: "Tank and pump", photo: "pumps", metric: "Tank level", unit: "%", d: 0, min: 0, max: 100, dir: "below", on: 20, reset: 30, hold: 3, interval: 15, view: [0, 70],
      out: "Pump", outIcon: "pump", act: [false, "stop the pump"], clear: [true, "start it again"], start: 45, initialOut: true,
      event: ["Big draw", "Someone opens every tap downstream: the level drops."],
      drift(v, out, s) { return v + (out ? -1.1 : 0.7) - (s.boost > 0 ? 2.5 : 0); } },
    coldroom: { title: "Cold room alarm", photo: "cold-room", metric: "Room temperature", unit: "°C", d: 1, min: -24, max: 0, dir: "above", on: -15, reset: -17, hold: 6, interval: 30, view: [-22, -4],
      out: "Alarm", outIcon: "bell", act: [true, "sound the alarm and alert the shift"], clear: [false, "silence it"], start: -18.5,
      event: ["Door left open", "A pallet goes in and the door stays open for a while."],
      drift(v, out, s) { const target = s.boost > 0 ? -6 : -19; return v + (target - v) * 0.06; } },
    line: { title: "Machine line stop", photo: "machines", metric: "Vibration", unit: "g", d: 2, step: 0.05, min: 0, max: 3, dir: "above", on: 1.5, reset: 1, hold: 10, interval: 30, view: [0, 2.6],
      out: "Line", outIcon: "gear", words: ["Stopped", "Running"], toggle: ["Restart the line", "Stop the line"],
      act: [false, "stop the line and email maintenance"], clear: null, notify: "Email to maintenance: vibration on line 2.", start: 0.8, initialOut: true,
      event: ["Bearing wears", "A bearing starts to fail: vibration climbs."],
      drift(v, out, s) { const target = !out ? 0.05 : s.boost > 0 ? 2.2 : 0.8; return v + (target - v) * 0.12; } },
  };
  const NOISE = { greenhouse: 0.45, tank: 0.6, coldroom: 0.35, line: 0.12 };

  function sandboxHTML(active) {
    return `<div class="sbx" data-sandbox>
      <p class="sbx-banner"><i class="dot st-pending"></i><b>Simulation.</b> This runs in your browser. Nothing here is connected to a real device.</p>
      <div class="sbx-tabs" role="tablist" aria-label="Scenario">${Object.entries(scenarios).map(([k, s]) => `<button type="button" role="tab" data-s="${k}" aria-selected="${k === active}">${img(s.photo, "sbx-tab-img", 'aria-hidden="true" alt=""')}<span>${s.title}</span></button>`).join("")}</div>
      <div class="sbx-grid">
        <div class="sbx-main">
          <div class="sbx-tiles">
            <div class="tile"><span class="tile-k" data-o="metric"></span><span class="tile-v num" data-o="value"></span><span class="tile-s" data-o="sensor"></span></div>
            <div class="tile"><span class="tile-k">Rule</span><span class="tile-v small" data-o="rule"></span><span class="tile-s" data-o="ruleSub"></span></div>
            <div class="tile tile-out"><span class="tile-k" data-o="outName"></span><span class="tile-icon" data-o="outIcon"></span><span class="tile-v small" data-o="out"></span></div>
          </div>
          <svg class="sbx-chart" viewBox="0 0 600 170" role="img" aria-label="The reading over the last minute and a half, with the rule's thresholds"></svg>
          <p class="sbx-why" aria-live="polite" data-o="why"></p>
          <div class="sbx-log"><h3>History</h3><ol data-o="log"></ol></div>
        </div>
        <div class="sbx-side">
          <fieldset><legend>The reading</legend>
            <div class="seg" role="radiogroup" aria-label="How the reading moves"><label><input type="radio" name="drive" value="auto" checked><span>Let it run</span></label><label><input type="radio" name="drive" value="hand"><span>Set it yourself</span></label></div>
            <label class="rng"><span data-o="handLbl"></span><input type="range" data-i="hand"></label>
            <div class="row"><button type="button" class="btn btn-secondary" data-a="event"></button><button type="button" class="btn btn-secondary" data-a="quiet">Sensor goes quiet</button></div>
          </fieldset>
          <fieldset><legend>The rule</legend>
            <p class="sbx-sentence" data-o="sentence"></p>
            <label class="rng"><span>Turns on at <b class="num" data-o="onV"></b></span><input type="range" data-i="on"></label>
            <label class="rng"><span>Resets at <b class="num" data-o="resetV"></b></span><input type="range" data-i="reset"></label>
            <label class="rng"><span>Hold time <b class="num" data-o="holdV"></b></span><input type="range" min="0" max="15" step="1" data-i="hold"></label>
            <label class="rng"><span>Minimum interval <b class="num" data-o="intV"></b></span><input type="range" min="0" max="60" step="5" data-i="interval"></label>
          </fieldset>
          <fieldset><legend data-o="outLegend"></legend>
            <div class="seg" role="radiogroup" aria-label="Who controls the output"><label><input type="radio" name="mode" value="auto" checked><span>Automatic</span></label><label><input type="radio" name="mode" value="manual"><span>Manual</span></label></div>
            <button type="button" class="btn btn-secondary" data-a="toggle" hidden></button>
          </fieldset>
          <div class="row"><button type="button" class="btn btn-secondary" data-a="pause">Pause</button><button type="button" class="btn btn-secondary" data-a="restart">Start over</button></div>
        </div>
      </div>
    </div>`;
  }

  function mountSandbox(root, initial) {
    const el = root.querySelector("[data-sandbox]");
    if (!el) return;
    const $ = (k) => el.querySelector(`[data-o="${k}"]`), inp = (k) => el.querySelector(`[data-i="${k}"]`), act = (k) => el.querySelector(`[data-a="${k}"]`);
    let sc, st, timer, paused = false;
    const clock = (t) => { const s = 8 * 3600 + 13 * 60 + t; return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60].map((n) => String(n).padStart(2, "0")).join(":"); };
    const u = (v) => `${fmt(v, sc.d)} ${sc.unit}`;
    const cond = (v) => (sc.dir === "above" ? v > st.on : v < st.on);
    const clr = (v) => (sc.dir === "above" ? v < st.reset : v > st.reset);
    const outWord = (o) => (sc.words ? sc.words[+o] : sc.outIcon === "bell" ? (o ? "Sounding" : "Quiet") : o ? "On" : "Off");
    const stp = () => sc.step ?? (sc.d ? 0.5 : 1);
    const log = (kind, text) => { st.log.unshift({ t: clock(st.t), kind, text }); st.log.length = Math.min(st.log.length, 14); };

    function load(key) {
      sc = scenarios[key];
      el.querySelectorAll("[role=tab]").forEach((b) => b.setAttribute("aria-selected", b.dataset.s === key));
      st = { key, t: 0, v: sc.start, base: sc.start, hist: [], on: sc.on, reset: sc.reset, hold: sc.hold, interval: sc.interval,
        out: !!sc.initialOut, mode: "auto", drive: "auto", quiet: false, boost: 0, held: 0, fired: false, last: -1e9, blocked: false, log: [], switches: 0 };
      for (const k of ["on", "reset", "hand"]) Object.assign(inp(k), { min: sc.min, max: sc.max, step: stp() });
      inp("on").value = st.on; inp("reset").value = st.reset; inp("hold").value = st.hold; inp("interval").value = st.interval; inp("hand").value = sc.start;
      el.querySelector('[name=drive][value=auto]').checked = true; el.querySelector('[name=mode][value=auto]').checked = true;
      act("event").textContent = sc.event[0]; act("event").title = sc.event[1];
      $("metric").textContent = sc.metric; $("outName").textContent = sc.out; $("outLegend").textContent = `The ${sc.out.toLowerCase()}`;
      // Calm history only: the visitor should watch the rule act, not find it done.
      st.hist = Array.from({ length: 60 }, () => sc.start + (Math.random() * 2 - 1) * NOISE[key]);
      log("info", `Simulation started. ${sc.out} is ${outWord(st.out).toLowerCase()}.`);
      render();
    }

    function tick(silent) {
      st.t++;
      if (st.boost > 0) st.boost--;
      if (st.drive === "auto") st.base = sc.drift(st.base, st.out, st);
      else st.base += (+inp("hand").value - st.base) * 0.5;
      st.base = Math.min(sc.max, Math.max(sc.min, st.base));
      st.v = st.quiet ? null : Math.min(sc.max, Math.max(sc.min, st.base + (Math.random() * 2 - 1) * NOISE[st.key]));
      st.hist.push(st.v); if (st.hist.length > 90) st.hist.shift();
      evaluate(silent);
    }

    function setOut(o, why) {
      if (st.out === o) return;
      st.out = o; st.switches++;
      log("cmd", `${sc.out} → ${outWord(o).toUpperCase()}${why ? ` (${why})` : ""}`);
      log("ok", `${sc.out} confirmed ${outWord(o).toLowerCase()}.`);
    }

    function evaluate(silent) {
      if (st.v == null) return; // unknown: nothing changes, nothing fires, nothing clears
      if (!st.fired) {
        if (cond(st.v)) {
          st.held++;
          if (st.held === 1 && !silent && st.hold > 0) log("in", `${sc.metric} ${u(st.v)}: ${sc.dir} ${u(st.on)}. Holding ${st.hold} s.`);
          if (st.held >= Math.max(1, st.hold)) {
            const wait = st.interval - (st.t - st.last);
            if (wait > 0) { if (!st.blocked && !silent) log("info", `Minimum interval: the rule acted ${st.t - st.last} s ago, so it waits ${wait} s more.`); st.blocked = true; return; }
            st.fired = true; st.last = st.t; st.blocked = false;
            if (!silent) log("fire", `Rule fired: ${sc.metric.toLowerCase()} stayed ${sc.dir} ${u(st.on)} for ${st.hold} s.`);
            if (st.mode === "auto") setOut(sc.act[0], "rule"); else if (!silent) log("info", `Manual mode: the rule would ${sc.act[1]}, so it only alerts you.`);
            if (sc.notify && !silent) log("cmd", sc.notify);
          }
        } else { if (st.held && !silent && !st.fired && st.held < st.hold) log("info", `Dropped back after ${st.held} s. Brief spike ignored.`); st.held = 0; st.blocked = false; }
      } else if (clr(st.v)) {
        st.fired = false; st.held = 0;
        if (!silent) log("fire", `Back ${sc.dir === "above" ? "below" : "above"} ${u(st.reset)}: rule re-armed.`);
        if (!sc.clear) { if (!silent && !st.out) log("info", `${sc.out} stays ${outWord(false).toLowerCase()}: it never restarts by itself.`); }
        else if (st.mode === "auto") setOut(sc.clear[0], "rule cleared");
      }
    }

    function ruleState() {
      if (st.v == null) return ["st-unknown", "Unknown", "No reading: nothing switches"];
      if (st.fired) return ["st-fired", "Fired", `resets ${sc.dir === "above" ? "below" : "above"} ${u(st.reset)}`];
      if (st.blocked) return ["st-pending", "Waiting", `minimum interval: ${st.interval - (st.t - st.last)} s left`];
      if (st.held) return ["st-pending", "Holding", `${st.held} of ${st.hold} s`];
      return ["st-online", "Armed", `watching for ${sc.dir} ${u(st.on)}`];
    }

    function why() {
      const s = sc.dir === "above" ? "above" : "below", back = sc.dir === "above" ? "below" : "above";
      if (st.v == null) return `The sensor stopped reporting. IO Driven treats that as <b>unknown</b>, not as “all clear”: the ${sc.out.toLowerCase()} stays ${outWord(st.out).toLowerCase()} and the rule neither fires nor resets until readings return.`;
      if (st.fired && st.mode === "manual") return `The rule fired, but you're in <b>manual</b> mode: it alerts instead of switching. You decide when the ${sc.out.toLowerCase()} changes.`;
      if (st.fired && !sc.clear) return `The ${sc.out.toLowerCase()} is <b>${outWord(st.out).toLowerCase()}</b> because ${sc.metric.toLowerCase()} stayed ${s} <b>${u(st.on)}</b> for ${st.hold} s, and maintenance was emailed. It won't restart by itself: the rule re-arms once it's ${back} <b>${u(st.reset)}</b> (now ${u(st.v)}), and a person restarts the ${sc.out.toLowerCase()} after checking it.`;
      if (!sc.clear && st.out === sc.act[0]) return `The ${sc.out.toLowerCase()} is ${outWord(st.out).toLowerCase()} and the rule has re-armed. A stopped ${sc.out.toLowerCase()} never restarts by itself: use <b>${sc.toggle[+st.out]}</b> once it's been checked.`;
      if (st.fired) return `The ${sc.out.toLowerCase()} is ${outWord(st.out).toLowerCase()} because ${sc.metric.toLowerCase()} stayed ${s} <b>${u(st.on)}</b> for ${st.hold} s. It will ${sc.clear[1]} once it's ${back} <b>${u(st.reset)}</b> (now ${u(st.v)}). The gap stops it flicking on and off.`;
      if (st.blocked) return `The condition is met, but the rule acted only ${st.t - st.last} s ago. <b>Minimum interval</b> makes it wait, whatever the data does.`;
      if (st.held) return `${sc.metric} is ${s} ${u(st.on)}. The rule is <b>holding</b>: it acts only if this lasts ${st.hold} s, so a brief spike is ignored.`;
      return `Everything is in range. The rule will ${sc.act[1]} if ${sc.metric.toLowerCase()} goes ${s} <b>${u(st.on)}</b> for ${st.hold} s.`;
    }

    function render() {
      $("value").textContent = st.v == null ? "—" : u(st.v);
      $("sensor").innerHTML = st.quiet ? `<i class="dot st-unknown"></i>No reading` : `<i class="dot st-online"></i>Reporting every second`;
      const [cls, word, sub] = ruleState();
      $("rule").innerHTML = `<span class="${cls}"><i class="dot"></i>${word}</span>`; $("ruleSub").textContent = sub;
      $("outIcon").innerHTML = icon[sc.outIcon](st.out); $("out").textContent = `${outWord(st.out)}${st.mode === "manual" ? " · manual" : ""}`;
      el.querySelector(".tile-out").classList.toggle("active", st.out);
      $("why").innerHTML = why();
      $("sentence").innerHTML = `When ${sc.metric.toLowerCase()} is ${sc.dir} <b>${u(st.on)}</b> for <b>${st.hold} s</b>, ${sc.act[1]}. ` + (sc.clear
        ? `${sc.clear[1][0].toUpperCase() + sc.clear[1].slice(1)} ${sc.dir === "above" ? "below" : "above"} <b>${u(st.reset)}</b>.`
        : `Re-arm ${sc.dir === "above" ? "below" : "above"} <b>${u(st.reset)}</b>; a person restarts it.`);
      $("onV").textContent = u(st.on); $("resetV").textContent = u(st.reset); $("holdV").textContent = `${st.hold} s`; $("intV").textContent = `${st.interval} s`;
      $("handLbl").innerHTML = `${sc.metric} <b class="num">${u(+inp("hand").value)}</b>`;
      inp("hand").disabled = st.drive !== "hand";
      act("quiet").textContent = st.quiet ? "Sensor reports again" : "Sensor goes quiet";
      act("pause").textContent = paused ? "Resume" : "Pause";
      const tg = act("toggle"); tg.hidden = !(st.mode === "manual" || (!sc.clear && !st.fired && st.out === sc.act[0])); tg.textContent = sc.toggle ? sc.toggle[+st.out] : `Turn the ${sc.out.toLowerCase()} ${st.out ? "off" : "on"}`;
      $("log").innerHTML = st.log.map((e) => `<li class="lg-${e.kind}"><time class="num">${e.t}</time><span>${esc(e.text)}</span></li>`).join("");
      // Chart
      const [lo, hi] = sc.view, W = 600, H = 170, Y = (v) => 10 + (1 - (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * (H - 20), X = (i) => (i / 89) * W;
      let d = "", pen = false;
      st.hist.forEach((v, i) => { const off = 90 - st.hist.length; if (v == null) { pen = false; return; } d += `${pen ? "L" : "M"}${X(i + off).toFixed(1)} ${Y(v).toFixed(1)} `; pen = true; });
      el.querySelector(".sbx-chart").innerHTML = `
        <line class="sf-on" x1="0" x2="${W}" y1="${Y(st.on)}" y2="${Y(st.on)}"/><text class="sf-lbl" x="${W - 6}" y="${Y(st.on) - 5}" text-anchor="end">${sc.dir === "above" ? "on" : "acts"} ${u(st.on)}</text>
        <line class="sf-off" x1="0" x2="${W}" y1="${Y(st.reset)}" y2="${Y(st.reset)}"/><text class="sf-lbl" x="${W - 6}" y="${Y(st.reset) + (sc.dir === "above" ? 14 : -5)}" text-anchor="end">resets ${u(st.reset)}</text>
        <path class="sf-line" d="${d}"/>`;
    }

    const start = () => { clearInterval(timer); timer = setInterval(() => { if (!paused) { tick(false); render(); } }, 700); };
    el.querySelectorAll("[role=tab]").forEach((b) => b.addEventListener("click", () => { load(b.dataset.s); history.replaceState(null, "", location.hash.split("/")[0] + "/" + b.dataset.s); }));
    el.addEventListener("input", (e) => {
      const k = e.target.dataset.i; if (!k) return;
      let v = +e.target.value;
      if (k === "on") { st.on = v; const gap = sc.dir === "above" ? st.reset >= v : st.reset <= v; if (gap) { st.reset = v + (sc.dir === "above" ? -1 : 1) * stp(); inp("reset").value = st.reset; } }
      if (k === "reset") { const ok = sc.dir === "above" ? v < st.on : v > st.on; if (!ok) { v = st.on + (sc.dir === "above" ? -1 : 1) * stp(); e.target.value = v; } st.reset = v; }
      if (k === "hold") st.hold = v; if (k === "interval") st.interval = v;
      render();
    });
    el.addEventListener("change", (e) => {
      if (e.target.name === "drive") { st.drive = e.target.value; if (st.drive === "hand") inp("hand").value = st.v ?? st.base; }
      if (e.target.name === "mode") { st.mode = e.target.value; log("info", st.mode === "manual" ? `Manual mode: you control the ${sc.out.toLowerCase()}; the rule only alerts.` : `Automatic mode: the rule controls the ${sc.out.toLowerCase()}.`); }
      render();
    });
    act("event").addEventListener("click", () => { st.boost = 25; if (st.drive === "hand") { st.drive = "auto"; el.querySelector('[name=drive][value=auto]').checked = true; } log("info", sc.event[1]); render(); });
    act("quiet").addEventListener("click", () => { st.quiet = !st.quiet; log("info", st.quiet ? "Sensor stopped reporting. Reading unknown: nothing switches." : "Sensor is reporting again."); render(); });
    act("toggle").addEventListener("click", () => { setOut(!st.out, "by hand"); render(); });
    act("pause").addEventListener("click", () => { paused = !paused; render(); });
    act("restart").addEventListener("click", () => load(st.key));
    load(scenarios[initial] ? initial : "greenhouse"); start();
    return () => clearInterval(timer);
  }

  // ---- Hash router --------------------------------------------------------
  // Pages are <section class="page" data-page="name">; "#try/tank" opens
  // page "try" with argument "tank". onShow(name, arg, el) runs after showing.
  function router(onShow) {
    let cleanup = null;
    const show = () => {
      const [name, arg] = (location.hash.slice(1) || "home").split("/");
      const pages = [...document.querySelectorAll(".page")];
      const target = pages.find((p) => p.dataset.page === name) || pages[0];
      pages.forEach((p) => p.classList.toggle("on", p === target));
      document.querySelectorAll("[data-nav]").forEach((a) => a.setAttribute("aria-current", a.dataset.nav === target.dataset.page ? "page" : "false"));
      if (cleanup) cleanup();
      cleanup = onShow(target.dataset.page, arg, target) || null;
      if (!location.hash.includes("/") || name !== "try") window.scrollTo({ top: 0 });
      const h = target.querySelector("h1"); if (h) { h.setAttribute("tabindex", "-1"); h.focus({ preventScroll: true }); }
    };
    addEventListener("hashchange", show); show();
  }

  // Shared mounting for the shared pages: call from each demo's onShow.
  function mountShared(name, arg, el) {
    mountContact(el); mountSafety(el);
    const stopH = mountHeroCard(el);
    const stopJ = mountJourney(el);
    const stopS = name === "try" ? mountSandbox(el, arg) : null;
    return () => { stopH && stopH(); stopJ && stopJ(); stopS && stopS(); };
  }

  // Hero card: one rule's life replayed (brief 6.1): reading rises, threshold
  // reached, fan on, reading falls, fan off at the reset, history grows.
  const HERO = [26.4, 27.1, 27.9, 28.8, 29.6, 30.3, 30.9, 31.4, 31.2, 30.6, 29.8, 29.0, 28.4, 27.8, 27.3, 26.9];
  function heroCardHTML() {
    return `<div class="hcard" data-hero aria-label="Example: a greenhouse fan rule, replayed" role="img">
      <div class="hcard-top"><span class="hcard-place">Greenhouse · Bay 2</span><span class="hcard-tag">Example replay</span></div>
      <div class="hcard-main"><div><span class="hcard-k">Temperature</span><span class="hcard-v num" data-h="v"></span></div><div class="hcard-fan" data-h="fan"></div></div>
      <div class="hcard-bar"><span class="hcard-fill" data-h="fill"></span><span class="hcard-mark on" style="left:${((30 - 25) / 8) * 100}%"><b>30 °C</b></span><span class="hcard-mark off" style="left:${((28 - 25) / 8) * 100}%"><b>28 °C</b></span></div>
      <p class="hcard-state" data-h="state"></p>
      <ol class="hcard-log" data-h="log"></ol>
    </div>`;
  }
  function mountHeroCard(root) {
    const el = root.querySelector("[data-hero]");
    if (!el) return;
    const q = (k) => el.querySelector(`[data-h="${k}"]`);
    let i = 0, held = 0, fan = false, log = [];
    const t = (n) => `14:02:${String(8 + n).padStart(2, "0")}`;
    const step = () => {
      const v = HERO[i];
      if (!fan && v > 30) { held++; if (held === 1) log.unshift([t(i), "Above 30 °C · holding"]); if (held >= 3) { fan = true; log.unshift([t(i), "Fan 1 → ON · confirmed"]); } }
      else if (!fan) held = 0;
      else if (v < 28) { fan = false; held = 0; log.unshift([t(i), "Below 28 °C · Fan 1 → OFF"]); }
      log = log.slice(0, 3);
      q("v").textContent = `${v.toFixed(1)} °C`;
      q("fill").style.width = `${Math.min(100, Math.max(0, ((v - 25) / 8) * 100))}%`;
      q("fill").classList.toggle("hot", v > 30);
      q("fan").innerHTML = icon.fan(fan) + `<span>Fan 1 · <b>${fan ? "On" : "Off"}</b></span>`;
      q("state").innerHTML = fan ? `<i class="dot st-fired"></i>Rule fired. Fan stays on until it's below 28 °C.` : held ? `<i class="dot st-pending"></i>Above 30 °C for ${held} s. Holding before acting.` : `<i class="dot st-online"></i>Watching: above 30 °C for 3 s → fan on.`;
      q("log").innerHTML = log.map(([a, b]) => `<li><time class="num">${a}</time>${b}</li>`).join("");
      i = (i + 1) % HERO.length; if (i === 0) { log = []; held = 0; fan = false; }
    };
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { for (let k = 0; k < 9; k++) step(); return; }
    step(); const timer = setInterval(step, 1000);
    return () => clearInterval(timer);
  }

  // The pages every demo shares, as <section class="page"> elements.
  function pagesHTML() {
    const head = (eyebrow, title, lead) => `<header class="inner page-head"><p class="eyebrow">${eyebrow}</p><h1>${title}</h1>${lead ? `<p class="lead">${lead}</p>` : ""}</header>`;
    const body = (html) => `<div class="inner" style="padding-block:32px 96px">${html}</div>`;
    return `
    <section class="page" data-page="try">${head("Try it · simulation", "Drive a rule yourself.", "Pick a situation, move the reading, change the rule and watch what the equipment would do, and why. No account, no device.")}${body(sandboxHTML("greenhouse"))}</section>
    <section class="page" data-page="how">${head("How it works", "Four steps, every time a sensor speaks.", "One greenhouse fan, followed from the reading to the record. Each step has technical details for whoever runs the system.")}
      ${body(`${journeyHTML()}
        <h2 class="h3" style="margin-top:72px">Built for equipment that can break</h2>
        <p class="lead" style="margin:-8px 0 22px">Sensors are noisy. A plain “above 30 °C, turn on” rule switches a relay on and off dozens of times an hour. Every rule has three safeguards; switch them off to see why.</p>
        ${safetyHTML()}
        <p class="deploy-note">The safeguards protect equipment from noisy data. They don't replace certified safety systems or the protections built into the equipment itself.</p>`)}</section>
    <section class="page" data-page="devices">${head("Devices and integrations", "Connect what you have, or start with a board.", "Grouped by how much you want to do yourself. Protocol names are there when you need them.")}${body(integrationsHTML())}</section>
    <section class="page" data-page="plans">${head("Plans and deployment", "Run it where your data needs to live.", "Choose who runs it and where the data sits. Everything else stays the same.")}${body(`${deploymentHTML()}<h2 class="h3">Plans</h2>${plansHTML()}`)}</section>
    <section class="page" data-page="contact">${head("Contact", "Tell us what you want to watch and what should happen.")}${body(`${contactHTML()}<h2 class="h3">Before you ask</h2>${faqHTML()}`)}</section>
    <section class="page" data-page="sites">${roleHTML("sites", ["#signup", "#try/greenhouse"])}</section>
    <section class="page" data-page="integrators">${roleHTML("integrators", ["#contact", "#devices"])}</section>
    <section class="page" data-page="developers">${roleHTML("developers", ["#docs", "#signup"])}</section>
    <section class="page" data-page="signup">${head("Demo stop", "This is where Create a workspace would go.", "The real button opens the existing sign-up page. Nothing to see in a design demo.")}${body(`<a class="btn btn-primary" href="#try">Try a rule instead</a>`)}</section>
    <section class="page" data-page="docs">${head("Demo stop", "This is where the developer documentation would open.", "Device contract, REST API reference and webhook signing, today in the repository docs.")}${body(`<a class="btn btn-primary" href="#developers">Back to developers</a>`)}</section>
    <section class="page" data-page="credits">${head("Photo credits", "Pictures on this site", "All free to use: public domain, CC0 or Creative Commons with attribution.")}${body(creditsHTML())}</section>`;
  }

  // Header dropdowns (.dd > button + .dd-panel) and the mobile menu
  // (.menu-btn toggles #mobile-menu). Close on Escape, outside click, navigation.
  function navUI() {
    const closeAll = () => {
      document.querySelectorAll(".dd.open").forEach((d) => { d.classList.remove("open"); d.querySelector("button").setAttribute("aria-expanded", "false"); });
      const m = document.getElementById("mobile-menu"); if (m) { m.classList.remove("open"); document.querySelector(".menu-btn")?.setAttribute("aria-expanded", "false"); }
    };
    document.querySelectorAll(".dd > button").forEach((b) => b.addEventListener("click", (e) => {
      e.stopPropagation(); const d = b.parentElement, open = !d.classList.contains("open"); closeAll();
      d.classList.toggle("open", open); b.setAttribute("aria-expanded", open);
    }));
    const mb = document.querySelector(".menu-btn");
    if (mb) mb.addEventListener("click", (e) => { e.stopPropagation(); const m = document.getElementById("mobile-menu"); const open = !m.classList.contains("open"); closeAll(); m.classList.toggle("open", open); mb.setAttribute("aria-expanded", open); });
    document.addEventListener("click", (e) => { if (!e.target.closest(".dd-panel, #mobile-menu")) closeAll(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeAll(); });
    addEventListener("hashchange", closeAll);
  }

  // Demo-only theme switch (light default, like the other demos).
  function themeChip() {
    const b = document.getElementById("theme"), r = document.documentElement;
    if (!b) return;
    const dark = () => (r.dataset.theme ? r.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches);
    const label = () => (b.textContent = dark() ? "Light" : "Dark");
    b.onclick = () => { r.dataset.theme = dark() ? "light" : "dark"; label(); };
    label();
  }

  window.IOD = { esc, photos, img, hero, businesses, steps, roles, integrations, deployment, plans, faq, scenarios, statusChip,
    pages: pagesHTML,
    html: { heroCard: heroCardHTML, journey: journeyHTML, safety: safetyHTML, integrations: integrationsHTML, deployment: deploymentHTML, plans: plansHTML, contact: contactHTML, faq: faqHTML, credits: creditsHTML, role: roleHTML, sandbox: sandboxHTML },
    mount: { shared: mountShared, sandbox: mountSandbox, safety: mountSafety, journey: mountJourney, contact: mountContact },
    router, navUI, themeChip, simulateSafety };
})();
