/* Academic presentation controller, offline/live demo switcher, timed study notebook & viva engine */
const $ = (selector) => document.querySelector(selector);
const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (ch) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])
  );

// Escape HTML safely and render inline backtick tokens as clean monospace <code> tags
const rich = (value) => esc(value).replace(/`([^`]+)`/g, "<code>$1</code>");

const records = window.lessons;
const numbers = Array.from({ length: 15 }, (_, i) => i + 1);
// Planned timing allocation totaling 1,050s (17:30), reserving 2:30 buffer under the 20:00 hard cutoff
const seconds = [20, 55, 55, 70, 50, 85, 80, 75, 75, 90, 85, 80, 85, 100, 45];
const TOTAL_TARGET_SEC = seconds.reduce((a, b) => a + b, 0); // 1050s = 17:30
const clock = (sec) => Math.floor(sec / 60) + ":" + String(Math.floor(sec % 60)).padStart(2, "0");

const speaker = (i) => (i <= 5 ? 0 : i <= 9 ? 1 : i <= 12 ? 2 : 3);
const nameOf = (i) => window.team[speaker(i)][0];
const words = (s) => String(s || "").trim().split(/\s+/).length;
const href = (mode, i) => "#" + mode + "/" + i;

function getGroupNumber() {
  try {
    const saved = localStorage.getItem("ly_group_number");
    if (saved && saved.trim()) return saved.trim();
  } catch (_) {}
  return window.groupNumber || "[Enter Group No.]";
}

function getLiveAtlasUrl() {
  try {
    const saved = localStorage.getItem("ly_live_atlas_url");
    if (saved && saved.trim()) return saved.trim();
  } catch (_) {}
  return "http://127.0.0.1:4173/";
}

const sourceLink = (path) =>
  '<a target="_blank" rel="noopener" href="' +
  esc(path.startsWith("https://") ? path : "../" + path) +
  '">' +
  esc(path.replace(/^https:\/\/doi\.org\//, "DOI: ")) +
  "</a>";

const sources = (paths) => '<ul class="sources">' + paths.map((p) => "<li>" + sourceLink(p) + "</li>").join("") + "</ul>";
const pic = (img, caption) =>
  '<figure><img src="' + esc(img) + '" alt="' + esc(caption) + '"><figcaption>' + rich(caption) + "</figcaption></figure>";

const points = (arr) =>
  '<div class="pointlist">' +
  (arr || [])
    .map((val) => {
      const [a, ...b] = val.split("|");
      return '<div class="point">' + (b.length ? "<strong>" + rich(a) + "</strong>" + rich(b.join("|")) : rich(a)) + "</div>";
    })
    .join("") +
  "</div>";

let mode = "present",
  current = 1,
  demoIndex = 0,
  vivaFilter = "",
  vivaQuery = "",
  timerStart = 0,
  elapsed = 0,
  showPresenterTimer = false;

function cover(s) {
  return (
    '<img class="covermap" src="assets/kalpi-relief.jpg" alt="Copernicus GLO-30 shaded surface relief and 5-metre contours at Kalpi">' +
    '<div class="coverinner">' +
    '<span class="course">' +
    esc(s.courseHeader || "B.Tech. Semester V · Geographic Information Systems") +
    "</span>" +
    "<h1>Lower Yamuna<br>Flood Intelligence<br>Atlas</h1>" +
    '<p class="subtitle">' +
    esc(s.takeaway) +
    "</p>" +
    '<div class="credits">' +
    '<p>Group ' +
    esc(getGroupNumber()) +
    " · Final Course Evaluation</p>" +
    '<div class="membergrid">' +
    window.team
      .map(([name, roll]) => "<div><b>" + esc(name) + "</b><small>" + esc(roll) + "</small></div>")
      .join("") +
    "</div></div></div>" +
    '<span class="covercap">' +
    esc(s.caption) +
    " · 5 m contours</span>"
  );
}

function renderSlide(i) {
  const s = records[i];
  const article = document.createElement("article");
  const extraClass =
    i === 6 ? " wide" : i === 7 ? " s7" : i === 8 ? " s8" : i === 10 ? " s10" : i === 11 ? " twomaps" : i === 15 ? " s15" : "";
  article.className = "slide s" + i + extraClass;
  article.dataset.slide = i;
  article.setAttribute("aria-label", "Slide " + i + ". " + s.title);

  if (i === 1) {
    article.innerHTML = cover(s);
    return article;
  }

  let content = "";

  if (i === 4 && s.datasetTable) {
    content =
      pic(s.figure, s.caption) +
      '<div><table class="dataset-table"><thead><tr><th>Dataset</th><th>Source &amp; Scale</th><th>Period &amp; Role</th></tr></thead><tbody>' +
      s.datasetTable
        .map(([d, src, role]) => "<tr><td>" + esc(d) + "</td><td>" + esc(src) + "</td><td>" + esc(role) + "</td></tr>")
        .join("") +
      "</tbody></table></div>";
  } else if (i === 7 && s.insetFigure) {
    content =
      pic(s.figure, s.caption) +
      '<div class="right-col">' +
      '<img class="inset-img" src="' +
      esc(s.insetFigure) +
      '" alt="' +
      esc(s.insetCaption || "HAND vertical elevation diagram") +
      '">' +
      points(s.points) +
      (s.formula ? '<div class="formula-bar">' + s.formula + "</div>" : "") +
      "</div>";
  } else if (i === 8 && s.rightFigure) {
    content =
      pic(s.figure, s.caption) +
      '<div class="right-col">' +
      '<img src="' +
      esc(s.rightFigure) +
      '" alt="' +
      esc(s.rightCaption || "Portable terrain feature tiers and rank ensemble") +
      '">' +
      (s.formula ? '<div class="formula-bar">' + s.formula + "</div>" : "") +
      "</div>";
  } else if ((i === 10 || i === 11) && s.secondFigure) {
    content = pic(s.figure, s.caption) + pic(s.secondFigure, s.secondCaption) + points(s.points);
  } else if (i === 14 && s.demo?.length) {
    const stepLabels = ["1. Radar", "2. Ensemble", "3. Rasūlpur", "4. Route"];
    content =
      pic(s.demo[0][1], s.demo[0][0]) +
      "<div>" +
      points(s.points) +
      '<p class="demostatus"></p>' +
      '<div class="democontrols">' +
      '<a id="live-atlas-link" class="linkbutton" target="lower-yamuna-live" href="' +
      esc(getLiveAtlasUrl()) +
      '">Open Live Atlas</a>' +
      stepLabels
        .map((lbl, idx) => '<button type="button" class="demo-step' + (idx === 0 ? " active-step" : "") + '" data-demo-step="' + idx + '">' + esc(lbl) + "</button>")
        .join("") +
      '<button type="button" class="demo-prev" aria-label="Previous fallback capture">‹</button>' +
      '<button type="button" class="demo-next" aria-label="Next fallback capture">›</button>' +
      "</div></div>";
  } else if (i === 15 && s.pillars) {
    content = s.pillars
      .map(
        ([cls, heading, items]) =>
          '<div class="pillar-col ' +
          esc(cls) +
          '"><h3>' +
          esc(heading) +
          "</h3><ul>" +
          items.map((item) => "<li>" + rich(item) + "</li>").join("") +
          "</ul></div>"
      )
      .join("");
  } else {
    content = (s.figure ? pic(s.figure, s.caption) : "") + "<div>" + points(s.points) + (s.formula ? '<div class="formula-bar">' + s.formula + "</div>" : "") + "</div>";
    if (i === 5 || i === 6) {
      content = pic(s.figure, s.caption) + points(s.points) + (s.formula ? '<div class="formula-bar">' + s.formula + "</div>" : "");
    }
  }

  article.innerHTML =
    '<div class="head"><span>' +
    esc(s.kicker) +
    '</span><span class="folio">' +
    String(i).padStart(2, "0") +
    " / 15</span></div>" +
    "<h2>" +
    esc(s.title) +
    "</h2>" +
    '<div class="bodygrid">' +
    content +
    "</div>" +
    '<p class="endline">' +
    esc(s.takeaway) +
    "</p>";

  return article;
}

function updateDemo() {
  const s = records[14],
    deck = $(".s14");
  if (!s?.demo?.length || !deck) return;
  const [label, file] = s.demo[demoIndex];
  const img = deck.querySelector("figure img");
  img.src = file;
  img.alt = label;
  deck.querySelector("figcaption").textContent = label;
  deck.querySelector(".demostatus").textContent = "Offline fallback capture · Step " + (demoIndex + 1) + " of " + s.demo.length;
  deck.querySelector(".demo-prev").disabled = demoIndex === 0;
  deck.querySelector(".demo-next").disabled = demoIndex === s.demo.length - 1;
  deck.querySelectorAll(".demo-step").forEach((btn, idx) => btn.classList.toggle("active-step", idx === demoIndex));
}

function refreshSlide1Group() {
  const s1 = $(".s1");
  if (s1 && records[1]) {
    s1.innerHTML = cover(records[1]);
  }
  const link = $("#live-atlas-link");
  if (link) link.href = getLiveAtlasUrl();
}

function resize() {
  if (mode !== "present") return;
  const stage = $("#stage");
  const scale = Math.min(stage.clientWidth / 1440, stage.clientHeight / 810);
  $("#frame").style.width = 1440 * scale + "px";
  $("#frame").style.height = 810 * scale + "px";
  $("#slides").style.transform = "scale(" + scale + ")";
}

const qaBox = (q, a, extra = "") =>
  "<details><summary>" + rich(q) + "</summary><p>" + rich(a) + "</p>" + extra + "</details>";

const section = (title, body) => '<div class="study-block"><h3>' + esc(title) + "</h3><p>" + body + "</p></div>";

function assignment(i) {
  const s = records[i];
  return (
    '<div class="meta">Assigned to ' +
    esc(nameOf(i)) +
    " · Target duration " +
    clock(seconds[i - 1]) +
    " · ~" +
    words(s.script) +
    " spoken words</div>"
  );
}

function lesson(i) {
  const s = records[i];
  const figs = [];
  if (s.figure) figs.push(pic(s.figure, s.caption));
  if (s.insetFigure) figs.push(pic(s.insetFigure, s.insetCaption || "HAND relative vertical distance inset"));
  if (s.rightFigure) figs.push(pic(s.rightFigure, s.rightCaption || "Portable morphometry features and rank ensemble"));
  if (s.secondFigure) figs.push(pic(s.secondFigure, s.secondCaption || "Comparative figure"));
  if (i === 14 && s.demo) s.demo.forEach(([lbl, file]) => figs.push(pic(file, "Fallback screenshot · " + lbl)));

  const sectionOrder = [
    ["A. What this slide is trying to communicate", "purpose"],
    ["B. Prerequisite concepts", "prereq"],
    ["C. Detailed project-specific explanation", "project"],
    ["D. Mathematical understanding", "math"],
    ["E. How to interpret every figure", "figureGuide"],
    ["F. Why we chose this approach", "choice"],
  ];

  let bodyHtml =
    assignment(i) +
    "<h2>" +
    esc(s.title) +
    "</h2>" +
    "<p><strong>Core takeaway:</strong> " +
    esc(s.takeaway) +
    "</p>";

  if (s.notesAtoF) {
    bodyHtml += sectionOrder.map(([heading, k]) => section(heading, rich(s.notesAtoF[k] || ""))).join("");
  } else {
    bodyHtml += (s.study || []).map(([h, p]) => section(h, rich(p))).join("");
  }

  if (figs.length) {
    bodyHtml += '<div class="study-grid-figs">' + figs.join("") + "</div>";
  }

  bodyHtml +=
    '<div class="study-block"><h3>G. What I should actually say (' +
    clock(seconds[i - 1]) +
    ')</h3><p class="script">' +
    esc(s.script) +
    "</p>" +
    (s.skipIfLate ? "<p><strong>If running behind schedule:</strong> " + esc(s.skipIfLate) + "</p>" : "") +
    "</div>";

  bodyHtml +=
    '<div class="study-block"><h3>H. Questions the professor may ask (' +
    s.qa.length +
    ")</h3>" +
    s.qa.map(([q, a]) => qaBox(q, a)).join("") +
    "</div>";

  bodyHtml +=
    '<div class="study-block"><h3>I. Common mistakes to avoid</h3><div class="mistake-box">' +
    rich(s.mistakes || "") +
    "</div></div>";

  bodyHtml +=
    '<div class="study-block"><h3>J. Source and evidence traceability</h3>' +
    sources(s.sources) +
    "</div>";

  bodyHtml +=
    '<div class="study-block"><h3>K. Learning priority</h3>' +
    '<p><span class="priority-tag">Study tiering</span></p>' +
    "<p>" +
    rich(s.priorityNotes || "") +
    "</p></div>";

  bodyHtml += '<p><a class="jumpback" href="' + href("present", i) + '">← View Slide ' + i + " in Presentation Mode</a></p>";
  return bodyHtml;
}

function teamPage() {
  let t = 0;
  const checkpoints = numbers.map((i) => {
    const start = t;
    t += seconds[i - 1];
    return [clock(start), clock(t)];
  });

  const setupBox =
    '<div class="group-editor">' +
    "<label><strong>Group Number (editable before presentation):</strong> " +
    '<input id="group-input" type="text" value="' +
    esc(getGroupNumber()) +
    '" placeholder="e.g. 04" size="18"></label>' +
    '<button type="button" id="save-group-btn">Apply to Slide 1</button>' +
    '<label>Live Atlas URL: <input id="atlas-url-input" type="text" value="' +
    esc(getLiveAtlasUrl()) +
    '" size="24"></label>' +
    '<button type="button" id="save-atlas-btn">Save URL</button>' +
    "</div>";

  const clockRow =
    '<div class="clockrow">' +
    "<strong>Rehearsal Stopwatch (Target 17:30 · Hard Stop 20:00)</strong>" +
    '<span id="team-clock-read" class="timeread"></span>' +
    '<button type="button" data-clock="toggle">' +
    (timerStart ? "Pause" : "Start") +
    "</button>" +
    '<button type="button" data-clock="reset">Reset</button>' +
    "</div>";

  const timelineTable =
    "<table><thead><tr><th>Window</th><th>Slide</th><th>Speaker</th><th>Duration</th><th>Focus</th></tr></thead><tbody>" +
    numbers
      .map(
        (i) =>
          "<tr><td>" +
          checkpoints[i - 1].join("–") +
          "</td><td><a href='#study/" +
          i +
          "'>" +
          i +
          ". " +
          esc(records[i].title) +
          "</a></td><td>" +
          esc(nameOf(i)) +
          "</td><td>" +
          clock(seconds[i - 1]) +
          "</td><td>" +
          esc(records[i].kicker) +
          "</td></tr>"
      )
      .join("") +
    "</tbody></table>";

  const speakerSections = window.team
    .map(([name, roll], j) => {
      const block = numbers.filter((i) => speaker(i) === j);
      const sum = block.reduce((a, i) => a + seconds[i - 1], 0);
      return (
        "<h3>" +
        esc(name) +
        " (" +
        esc(roll) +
        ") · Allocated " +
        clock(sum) +
        " (Slides " +
        block[0] +
        "–" +
        block[block.length - 1] +
        ")</h3>" +
        "<p>" +
        esc(window.speakerBriefs[j]) +
        "</p>" +
        block
          .map((i) => {
            const s = records[i];
            return (
              "<details><summary>" +
              checkpoints[i - 1].join("–") +
              " · Slide " +
              i +
              ": " +
              esc(s.title) +
              " (" +
              clock(seconds[i - 1]) +
              ")</summary>" +
              '<p class="script">' +
              esc(s.script) +
              "</p>" +
              (s.skipIfLate ? "<p><b>Skip if behind:</b> " + esc(s.skipIfLate) + "</p>" : "") +
              '<p><a href="#study/' +
              i +
              '">Full A–K Study Guide, Formulas &amp; Q&amp;As →</a></p></details>'
            );
          })
          .join("") +
        '<p class="mistake-box"><strong>Spoken transition to next speaker:</strong> ' +
        esc(window.handoffs[j]) +
        "</p>"
      );
    })
    .join("");

  return (
    "<h2>Speaking Assignments, Timing &amp; Handoffs</h2>" +
    "<p>Planned total speaking &amp; live demonstration time is <strong>17:30</strong>, preserving a <strong>2:30 buffer</strong> before the professor's strict 20:00 cutoff. Speak at a calm ~125–135 words/min and pause briefly on each primary figure.</p>" +
    setupBox +
    clockRow +
    timelineTable +
    speakerSections +
    "<h3>Emergency Pacing Protocol (To Guarantee Finishing Under 20:00)</h3>" +
    "<p>If cumulative time reaches <strong>15:00</strong> before Slide 14 finishes: (1) omit switching from Historical Radar to the Ensemble layer in the live tab or step directly to Screenshot 3 (Rasūlpur) &amp; Screenshot 4 (Route), (2) keep Slide 15 to the 3 core headline takeaways (~30s), guaranteeing conclusion well before 19:30.</p>"
  );
}

function quickPage() {
  return (
    "<h2>Final-Hour Revision Sheet</h2>" +
    "<p>High-yield synthesis for final rehearsal before the room opens.</p>" +
    (window.revision || [])
      .map(([h, htmlContent]) => '<div class="study-block"><h3>' + esc(h) + "</h3>" + htmlContent + "</div>")
      .join("") +
    "<h3>Top 20 High-Priority Viva Questions</h3>" +
    (window.priority || [])
      .map(([i, j], idx) => {
        const [q, a] = records[i].qa[j];
        return qaBox((idx + 1) + ". " + q, a, '<a href="' + href("study", i) + '">Evidence &amp; math notes · Slide ' + i + "</a>");
      })
      .join("")
  );
}

function notePage(key) {
  const sel = Number(key);
  const isLesson = Number.isInteger(sel) && sel > 0 && sel <= 15;
  const activeTab = isLesson ? "1" : key;
  const notebook = $("#notebook");

  notebook.innerHTML =
    '<div class="learnhead"><h1>Team Study Notebook</h1>' +
    '<div class="subnav">' +
    [
      ["1", "Slide-by-Slide (A–K)"],
      ["team", "Team & Timing"],
      ["revision", "Final-Hour Revision"],
      ["evidence", "Evidence Index"],
    ]
      .map(([k, v]) => '<a class="' + (activeTab === k ? "sel" : "") + '" href="#study/' + k + '">' + v + "</a>")
      .join("") +
    "</div></div>" +
    '<div class="learnlayout">' +
    '<aside class="lessonmenu" aria-label="Slide index">' +
    numbers
      .map(
        (i) =>
          '<a class="' +
          (sel === i ? "sel" : "") +
          '" href="#study/' +
          i +
          '">' +
          String(i).padStart(2, "0") +
          " · " +
          esc(records[i].title) +
          "</a>"
      )
      .join("") +
    "</aside>" +
    '<article class="reading"></article></div>';

  const body = notebook.querySelector(".reading");
  if (isLesson) {
    body.innerHTML = lesson(sel);
  } else if (key === "team") {
    body.innerHTML = teamPage();
    drawClock();
  } else if (key === "revision") {
    body.innerHTML = quickPage();
  } else {
    body.innerHTML =
      "<h2>Claim &amp; Repository Evidence Traceability</h2>" +
      '<p>Every slide statement, mathematical formula, map, and count is tied directly to archived repository files. See also <a target="_blank" href="assets/figures.md">cartographic provenance (figures.md)</a> and <a target="_blank" href="README.md">presentation runbook (README.md)</a>.</p>' +
      numbers
        .map(
          (i) =>
            "<details open><summary>Slide " +
            i +
            " · " +
            esc(records[i].title) +
            "</summary><p>" +
            esc(records[i].takeaway) +
            "</p>" +
            sources(records[i].sources) +
            '<a href="#study/' +
            i +
            '">Open full Slide ' +
            i +
            " notes</a></details>"
        )
        .join("");
  }
}

function vivaPage() {
  $("#notebook").innerHTML =
    '<div class="learnhead"><h1>Project-Specific Viva Preparation Bank</h1></div>' +
    '<article class="reading"><div class="vivatools">' +
    '<label>Domain <select id="topic"><option value="">All 8 domains</option>' +
    window.topics.map((t) => "<option>" + esc(t.title) + "</option>").join("") +
    "</select></label>" +
    '<label>Search keyword <input id="query" type="search" placeholder="e.g. HAND, ties, CWC, Betwa, 500 m, NH27"></label>' +
    '<a href="#study/revision">Jump to Top 20 Questions →</a>' +
    '</div><div id="questions"></div></article>';
  $("#topic").value = vivaFilter;
  $("#query").value = vivaQuery;
  filterViva();
}

function filterViva() {
  const query = vivaQuery.trim().toLowerCase();
  const blocks = window.topics
    .filter((t) => !vivaFilter || t.title === vivaFilter)
    .map((t) => {
      const items = [
        ...(t.extra || []).map((x) => ({ ...x, slideLink: x.slide ? "#study/" + x.slide : "#study/evidence" })),
        ...t.slides.flatMap((i) =>
          records[i].qa.map(([q, a]) => ({
            q,
            a,
            evidence: "Slide " + i + " · " + records[i].sources.slice(0, 2).join(", "),
            caveat: records[i].mistakes || "Distinguish observed radar change, relative terrain ranking, and field confirmation.",
            slideLink: "#study/" + i,
          }))
        ),
      ].filter((item) => (item.q + " " + item.a + " " + (item.evidence || "") + " " + (item.caveat || "")).toLowerCase().includes(query));

      if (!items.length) return "";
      return (
        "<h3>" +
        esc(t.title) +
        " (" +
        items.length +
        ")</h3>" +
        items
          .map((item) =>
            qaBox(
              item.q,
              item.a,
              "<p><b>Repository evidence:</b> " +
                rich(item.evidence) +
                (item.caveat ? "<br><b>Key caveat:</b> " + rich(item.caveat) : "") +
                '<br><a href="' +
                esc(item.slideLink) +
                '">Related study notes →</a></p>'
            )
          )
          .join("")
      );
    })
    .join("");
  $("#questions").innerHTML = blocks || "<p>No matching viva questions found. Try clearing the search filter.</p>";
}

function route() {
  const [target, key = "1"] = location.hash.slice(1).split("/");
  mode = ["study", "viva"].includes(target) ? target : "present";
  current = Math.min(15, Math.max(1, parseInt(key, 10) || 1));
  const present = mode === "present";

  $("#stage").hidden = !present;
  $(".controls").hidden = !present;
  $("#notebook").hidden = present;

  document.querySelectorAll("[data-mode]").forEach((a) => {
    const dm = a.dataset.mode;
    const isCurrent =
      (present && dm === "present") ||
      (mode === "viva" && dm === "viva") ||
      (mode === "study" && key === "team" && dm === "team") ||
      (mode === "study" && key === "revision" && dm === "revision") ||
      (mode === "study" && !["team", "revision"].includes(key) && dm === "study");
    if (isCurrent) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });

  if (present) {
    document.querySelectorAll(".slide").forEach((el) => el.classList.toggle("active", Number(el.dataset.slide) === current));
    $("#jump").value = current;
    $("#prev").disabled = current === 1;
    $("#next").disabled = current === 15;
    const pill = $("#speaker-pill");
    if (pill) pill.textContent = nameOf(current) + " · " + clock(seconds[current - 1]);
    resize();
  } else {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    if (mode === "study") notePage(key);
    else vivaPage();
  }
  window.scrollTo(0, 0);
}

function move(n) {
  location.hash = href("present", Math.max(1, Math.min(15, current + n)));
}

async function fullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch (_) {}
}

function drawClock() {
  const secElapsed = (elapsed + (timerStart ? Date.now() - timerStart : 0)) / 1000;
  const formatted = clock(secElapsed) + " / " + clock(TOTAL_TARGET_SEC);
  const warn = secElapsed > TOTAL_TARGET_SEC;
  const teamClock = $("#team-clock-read");
  if (teamClock) {
    teamClock.textContent = formatted;
    teamClock.classList.toggle("warn", warn);
  }
  const presClock = $("#presenter-clock");
  if (presClock) {
    presClock.textContent = formatted;
    presClock.classList.toggle("warn", warn);
  }
}

for (const i of numbers) {
  $("#slides").append(renderSlide(i));
  $("#jump").add(new Option(String(i).padStart(2, "0") + " / 15 · " + records[i].title, i));
}

$("#prev").onclick = () => move(-1);
$("#next").onclick = () => move(1);
$("#jump").onchange = (e) => (location.hash = href("present", e.target.value));
$("#print").onclick = () => window.print();
$("#full").onclick = fullscreen;

$("#toggle-timer-ui").onclick = () => {
  showPresenterTimer = !showPresenterTimer;
  $("#presenter-timer-wrap").hidden = !showPresenterTimer;
  drawClock();
};
$("#timer-toggle").onclick = () => {
  if (timerStart) {
    elapsed += Date.now() - timerStart;
    timerStart = 0;
  } else {
    timerStart = Date.now();
  }
  $("#timer-toggle").textContent = timerStart ? "Pause" : "Start";
  drawClock();
};
$("#timer-reset").onclick = () => {
  timerStart = 0;
  elapsed = 0;
  $("#timer-toggle").textContent = "Start";
  drawClock();
};

document.addEventListener("fullscreenchange", () => {
  document.body.classList.toggle("showtime", !!document.fullscreenElement);
  resize();
});

document.addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || mode !== "present" || ["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName)) return;
  if (["ArrowRight", "PageDown", " "].includes(e.key)) {
    e.preventDefault();
    move(1);
  } else if (["ArrowLeft", "PageUp"].includes(e.key)) {
    e.preventDefault();
    move(-1);
  } else if (e.key === "Home") {
    e.preventDefault();
    move(-15);
  } else if (e.key === "End") {
    e.preventDefault();
    move(15);
  } else if (e.key.toLowerCase() === "f") {
    e.preventDefault();
    fullscreen();
  } else if (e.key.toLowerCase() === "t") {
    e.preventDefault();
    $("#toggle-timer-ui").click();
  }
});

document.addEventListener("click", (e) => {
  if (e.target.matches(".demo-prev, .demo-next")) {
    demoIndex += e.target.matches(".demo-next") ? 1 : -1;
    updateDemo();
  } else if (e.target.matches(".demo-step")) {
    demoIndex = Number(e.target.dataset.demoStep);
    updateDemo();
  } else if (e.target.dataset.clock) {
    if (e.target.dataset.clock === "reset") {
      timerStart = 0;
      elapsed = 0;
    } else if (timerStart) {
      elapsed += Date.now() - timerStart;
      timerStart = 0;
    } else {
      timerStart = Date.now();
    }
    $("#timer-toggle").textContent = timerStart ? "Pause" : "Start";
    notePage("team");
  } else if (e.target.id === "save-group-btn") {
    const val = ($("#group-input")?.value || "").trim() || "[Enter Group No.]";
    try {
      localStorage.setItem("ly_group_number", val);
    } catch (_) {}
    refreshSlide1Group();
  } else if (e.target.id === "save-atlas-btn") {
    const val = ($("#atlas-url-input")?.value || "").trim() || "http://127.0.0.1:5173/";
    try {
      localStorage.setItem("ly_live_atlas_url", val);
    } catch (_) {}
    refreshSlide1Group();
  }
});

document.addEventListener("input", (e) => {
  if (e.target.id === "query") {
    vivaQuery = e.target.value;
    filterViva();
  }
});
document.addEventListener("change", (e) => {
  if (e.target.id === "topic") {
    vivaFilter = e.target.value;
    filterViva();
  }
});

window.addEventListener("resize", resize);
window.addEventListener("hashchange", route);
setInterval(drawClock, 500);
updateDemo();
route();
