let facultyStudents = [];
let facultyProjects = [];
let facultyDirectory = [];
let selectedFacultyStudent = null;
let facultyView = "overview";
let facultyProgressPage = 0;
let facultyFingerprint = "";
let facultyLoading = false;

const facultyById = (id) => document.getElementById(id);

function facultyElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined && text !== null) element.textContent = text;
  return element;
}

function facultyButton(label, action) {
  const button = facultyElement("button", "faculty-button", label);
  button.type = "button";
  button.addEventListener("click", action);
  return button;
}

function facultyDetail(label, value) {
  const row = facultyElement("div", "faculty-detail-row");
  row.append(facultyElement("strong", "", label), facultyElement("p", "", value || "Not recorded"));
  return row;
}

function facultyPagedCards(container, items, render, pageSize = 4) {
  if (!items.length) return;
  const cards = facultyElement("div", "faculty-record-grid");
  const navigation = facultyElement("nav", "record-pagination");
  navigation.setAttribute("aria-label", "Record pages");
  const previous = facultyElement("button", "", "Previous");
  const next = facultyElement("button", "", "Next");
  previous.type = next.type = "button";
  const position = facultyElement("span", "");
  let page = 0;
  const pages = Math.ceil(items.length / pageSize);
  function display() {
    cards.replaceChildren(...items.slice(page * pageSize, (page + 1) * pageSize).map(render));
    position.textContent = (page + 1) + " / " + pages;
    previous.disabled = page === 0;
    next.disabled = page === pages - 1;
  }
  previous.addEventListener("click", () => { page--; display(); });
  next.addEventListener("click", () => { page++; display(); });
  navigation.append(previous, position, next);
  if (pages > 1) container.append(navigation);
  container.append(cards);
  display();
}

function facultyListValue(value) {
  return Array.isArray(value) ? value.map((item) => typeof item === "string" ? item : item.technology || "").filter(Boolean).join(", ") : value || "";
}

async function facultyRequest(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok || !data.success) throw new Error(data.error || "Request could not be completed.");
  return data;
}

function facultyStatus(message) {
  facultyById("faculty-status").textContent = message;
}

function showFacultyView(view) {
  facultyView = view;
  facultyProgressPage = 0;
  document.querySelectorAll("[data-faculty-view]").forEach(button => {
    button.setAttribute("aria-pressed", String(button.dataset.facultyView === view));
  });
  document.querySelectorAll("[data-faculty-panel]").forEach(panel => {
    panel.hidden = !panel.dataset.facultyPanel.split(" ").includes(view);
  });
  if (view === "chat") loadFacultyChatHistory().catch(() => {});
  if (view === "tokens") loadFacultyTokenSummary().catch(() => {});
  if (view === "qa") loadFacultyDeliverables().catch(() => {});
}

function renderFacultyRoster() {
  const list = facultyById("faculty-student-list");
  const query = facultyById("faculty-search").value.trim().toLowerCase();
  list.replaceChildren();
  const matches = facultyStudents.filter((student) =>
    [student.name, student.department, student.roll_number].some((value) => value.toLowerCase().includes(query)));
  if (!matches.length) list.append(facultyElement("p", "faculty-empty", "No students to display. Open Supervision to manage requests."));
  matches.forEach((student) => {
    const button = facultyElement("a", "faculty-student-choice");
    button.href = `/faculty/students/${student.id}`;
    button.append(facultyElement("strong", "", student.name),
      facultyElement("span", "faculty-muted", student.department || "Department not provided"));
    if (student.unread_requests) button.append(facultyElement("span", "mentor-count", `${student.unread_requests} new message(s)`));
    list.append(button);
  });
}

function facultySectionIcon(kind) {
  const paths = {
    overview: ["M3 3h8v8H3zM13 3h8v5h-8zM13 10h8v11h-8zM3 13h8v8H3z"],
    profile: ["M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2", "M14 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0z"],
    notes: ["M5 3h14v18H5zM8 8h8M8 12h8M8 16h5"],
    tasks: ["M9 6h11M9 12h11M9 18h11M3 6l1 1 2-3M3 12l1 1 2-3M3 18l1 1 2-3"],
    updates: ["M5 4h14v16H5zM8 8h8M8 12h8M8 16h5"],
    plan: ["M4 5h7v6H4zM13 13h7v6h-7zM11 8h5v5"],
    risk: ["M12 3l10 18H2zM12 9v5M12 17h.01"],
    documents: ["M6 3h8l5 5v13H6zM14 3v6h5M9 13h7M9 17h7"],
    progress: ["M4 20h16M7 16v-5M12 16V7M17 16V4"],
    message: ["M4 5h16v11H9l-5 4zM8 9h8M8 12h5"]
  };
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "faculty-section-icon");
  (paths[kind] || paths.plan).forEach((d) => {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", d);
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "1.7");
    path.setAttribute("stroke-linecap", "round");
    path.setAttribute("stroke-linejoin", "round");
    svg.append(path);
  });
  return svg;
}

function facultySectionUrl(section, projectId) {
  const params = new URLSearchParams();
  if (section) params.set("section", section);
  if (projectId) params.set("project", projectId);
  const query = params.toString();
  return location.pathname + (query ? "?" + query : "");
}

function facultySectionTile(section, title, description, icon, projectId) {
  const link = facultyElement("a", "faculty-section-tile");
  link.href = facultySectionUrl(section, projectId);
  const symbol = facultyElement("span", "faculty-tile-icon");
  symbol.append(facultySectionIcon(icon));
  const text = facultyElement("span", "faculty-tile-text");
  text.append(facultyElement("strong", "", title), facultyElement("small", "", description));
  link.append(symbol, text, facultyElement("span", "faculty-tile-arrow", "›"));
  return link;
}

function facultyProgressSummary(project) {
  const box = facultyElement("div", "faculty-progress-summary");
  const counts = project.task_counts;
  const heading = facultyElement("div", "faculty-progress-heading");
  heading.append(facultySectionIcon("progress"), facultyElement("strong", "",
    project.completion_percentage === null ? "No tracking yet" : project.completion_percentage + "% complete"));
  const track = facultyElement("div", "faculty-track");
  const fill = facultyElement("div", "faculty-fill");
  fill.style.width = (project.completion_percentage || 0) + "%";
  track.append(fill);
  box.append(heading, track, facultyElement("small", "",
    counts.completed + " completed · " + counts.in_progress + " in progress · " + counts.pending + " pending"));
  return box;
}

function renderFacultyStudent() {
  const panel = facultyById("faculty-student-detail");
  panel.replaceChildren();
  const student = facultyStudents.find((item) => item.id === selectedFacultyStudent);
  if (!student) {
    panel.append(facultyElement("p", "faculty-empty", "Student not found in your roster."));
    return;
  }
  const params = new URLSearchParams(location.search);
  const section = params.get("section");
  const projects = facultyProjects.filter((project) => project.student_id === student.id);
  const project = projects.find((item) => String(item.id) === params.get("project"));
  const header = facultyElement("div", "faculty-profile-header");
  const identity = facultyElement("div", "");
  identity.append(facultyElement("p", "faculty-eyebrow", "Student workspace"),
    facultyElement("h2", "", student.name),
    facultyElement("p", "faculty-muted", [student.degree, student.department, student.semester].filter(Boolean).join(" · ")));
  const conversation = facultyElement("a", "faculty-conversation-link");
  conversation.href = "/mentoring?person=" + student.id;
  conversation.append(facultySectionIcon("message"), facultyElement("span", "", "Open conversation"));
  header.append(identity, conversation);
  panel.append(header);

  if (section) {
    const back = facultyElement("a", "faculty-section-back", "← Student overview");
    back.href = facultySectionUrl();
    panel.append(back);
    if (project && ["tasks", "updates", "plan", "risk"].includes(section)) {
      const nav = facultyElement("nav", "faculty-section-nav");
      nav.setAttribute("aria-label", "Project sections");
      [["tasks", "Tasks"], ["updates", "Weekly reports"], ["plan", "Plan"],
       ["risk", "Risk"]].forEach(([key, label]) => {
        const link = facultyElement("a", "", label);
        link.href = facultySectionUrl(key, project.id);
        if (key === section) link.setAttribute("aria-current", "page");
        nav.append(link);
      });
      panel.append(nav);
    }
    const content = facultyElement("section", "faculty-section-content");
    panel.append(content);
    if (section === "profile") {
      content.append(facultyElement("h3", "", "Academic profile"));
      const report = student.skill_report || {};
      const grid = facultyElement("div", "faculty-profile-grid");
      [
        ["Roll number", student.roll_number], ["Institution", student.institution],
        ["Skills", facultyListValue(student.skills)], ["Interests", facultyListValue(student.interests)],
        ["Achievements", student.achievements], ["Skill assessment", report.executive_summary],
        ["Suggested learning", facultyListValue(report.recommended_next_skills)]
      ].forEach(([label, value]) => grid.append(facultyDetail(label, value)));
      content.append(grid);
    } else if (section === "notes") {
      content.append(facultyElement("h3", "", "Mentoring notes"));
      renderFacultyNotes(content, student);
    } else if (project && ["tasks", "updates", "plan", "risk"].includes(section)) {
      renderFacultyProjectSection(content, project, section);
    } else {
      content.append(facultyElement("p", "faculty-empty", "Choose a project from the student overview."));
    }
    return;
  }

  const personal = facultyElement("div", "faculty-section-grid");
  personal.append(
    facultySectionTile("profile", "Academic profile", "Skills, interests and student details", "profile"),
    facultySectionTile("notes", "Mentoring notes", student.notes.length + " saved notes", "notes")
  );
  panel.append(personal, facultyElement("h3", "faculty-section-title", "Project workspaces"));
  if (!projects.length) panel.append(facultyElement("p", "faculty-empty", "No projects submitted yet."));
  projects.forEach((item) => {
    const card = facultyElement("article", "faculty-workspace-card");
    const heading = facultyElement("div", "faculty-project-heading");
    const title = facultyElement("div", "");
    title.append(facultyElement("p", "faculty-eyebrow", "Project"), facultyElement("h3", "", item.title));
    const badge = facultyElement("span", "faculty-badge", item.health);
    badge.dataset.health = item.health;
    heading.append(title, badge);
    card.append(heading, facultyProgressSummary(item));
    const grid = facultyElement("div", "faculty-section-grid");
    grid.append(
      facultySectionTile("tasks", "Timeline & tasks", item.task_counts.total + " tracked tasks", "tasks", item.id),
      facultySectionTile("updates", "Weekly reports", item.weekly_updates.length + " submitted reports", "updates", item.id),
      facultySectionTile("plan", "Project plan", "Scope, objectives and technologies", "plan", item.id),
      facultySectionTile("risk", "Risk & health", item.risk_level || "No recorded risk level", "risk", item.id)
    );
    card.append(grid);
    if (item.id) {
      const chatLink = facultyElement("a", "faculty-link", "Open Student Project AI Chat →");
      chatLink.href = `/project/${item.id}/chatbot`;
      chatLink.target = "_blank";
      chatLink.rel = "noopener";
      chatLink.style.display = "inline-block";
      chatLink.style.marginTop = ".65rem";
      card.append(chatLink);
    }
    panel.append(card);
  });
}

function renderFacultyProjectSection(content, project, section) {
  const titles = { tasks: "Timeline & tasks", updates: "Weekly reports", plan: "Project plan",
    risk: "Risk & health" };
  content.append(facultyElement("p", "faculty-eyebrow", project.title),
    facultyElement("h3", "", titles[section] || "Project details"));
  if (section === "tasks") {
    content.append(facultyProgressSummary(project));
    if (!project.tasks.length) content.append(facultyElement("p", "faculty-empty", "No tasks recorded."));
    const weeks = new Map();
    project.tasks.forEach((task) => {
      if (!weeks.has(task.week)) weeks.set(task.week, []);
      weeks.get(task.week).push(task);
    });
    facultyPagedCards(content, [...weeks.entries()], ([week, tasks]) => {
      const group = facultyElement("section", "faculty-record-card");
      group.append(facultyElement("h4", "", "Week " + week));
      tasks.forEach((task) => {
        const row = facultyElement("div", "faculty-task-row");
        const symbols = { completed: "✓", in_progress: "◷", pending: "○" };
        const status = facultyElement("span", "faculty-task-status",
          (symbols[task.status] || "○") + " " + task.status.replaceAll("_", " "));
        status.dataset.status = task.status;
        row.append(status, facultyElement("span", "", task.title));
        group.append(row);
      });
      return group;
    });
  } else if (section === "updates") {
    content.append(facultyElement("p", "faculty-muted",
      "Live milestone status includes task changes made through the chatbot or timeline. Submitted reflections appear separately."));
    const activeWeeks = (project.weekly_progress || []).filter(week =>
      week.reports.length || week.counts.completed || week.counts.in_progress
    ).sort((a, b) => b.week - a.week);
    if (!activeWeeks.length) content.append(facultyElement("p", "faculty-empty", "No recorded progress or submitted reports yet."));
    facultyPagedCards(content, activeWeeks, (week) => {
      const card = facultyElement("article", "faculty-record-card");
      card.append(facultyElement("h4", "", "Milestone week " + week.week));
      if (week.tasks.length) {
        const counts = facultyElement("div", "faculty-progress-counts");
        [["✓", "completed"], ["◷", "in_progress"], ["○", "pending"]].forEach(([symbol, status]) =>
          counts.append(facultyElement("span", "", symbol + " " + week.counts[status] + " " + status.replace("_", " "))));
        card.append(counts);
        const details = facultyElement("details", "faculty-task-details");
        details.append(facultyElement("summary", "", "View task status"));
        week.tasks.forEach(task => {
          const row = facultyElement("div", "faculty-task-row");
          const status = facultyElement("span", "faculty-task-status", task.status.replace("_", " "));
          status.dataset.status = task.status;
          row.append(status, facultyElement("span", "", task.title)); details.append(row);
        });
        card.append(details);
      }
      week.reports.forEach(report => {
        const entry = facultyElement("div", "faculty-reflection");
        entry.append(facultyElement("strong", "", "Submitted reflection"));
        [["Completed", report.completed], ["Pending", report.pending], ["Challenges", report.challenges],
          ["Comments", report.comments]].filter(([, value]) => value)
          .forEach(([label, value]) => entry.append(facultyDetail(label, value)));
        card.append(entry);
      });
      return card;
    });
  } else if (section === "plan") {
    const scope = project.scope || {};
    const stack = project.technology_stack || {};
    const grid = facultyElement("div", "faculty-profile-grid");
    [["Description", project.description], ["Feasibility score", project.feasibility_score == null ? "" : project.feasibility_score + "/100"],
     ["Problem statement", scope.problem_statement], ["Objectives", facultyListValue(scope.objectives)],
     ["Scope", scope.project_scope], ["Technologies", facultyListValue(stack.recommended_stack)],
     ["Skill gaps", facultyListValue(stack.skill_gaps)]].forEach(([label, value]) => grid.append(facultyDetail(label, value)));
    content.append(grid);
  } else if (section === "risk") {
    content.append(facultyDetail("Project health", project.health), facultyDetail("Risk level", project.risk_level),
      facultyDetail("Risk summary", project.risk_summary), facultyDetail("Mentor summary", project.mentor_summary));
  }
}

function renderFacultyNotes(panel, student) {
  panel.append(facultyElement("p", "faculty-muted", "Use the conversation page to share guidance and review mentor suggestions."));
  panel.append(facultyElement("h4", "faculty-section-title", "Mentoring notes"));
  const form = facultyElement("form", "faculty-note-form");
  const label = facultyElement("label", "", "Private faculty note");
  const input = facultyElement("textarea", "");
  input.rows = 3;
  input.maxLength = 4000;
  input.required = true;
  label.append(input);
  const save = facultyElement("button", "faculty-button", "Save note");
  save.type = "submit";
  form.append(label, save);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    save.disabled = true;
    try {
      await facultyRequest(`/api/faculty/students/${student.id}/notes`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ note: input.value })
      });
      await loadFacultyData();
      facultyStatus("Mentoring note saved.");
    } catch (error) { facultyStatus(error.message); }
    finally { save.disabled = false; }
  });
  panel.append(form);
  student.notes.forEach((note) => {
    const entry = facultyElement("div", "faculty-note-entry");
    entry.append(facultyDetail(new Date(note.created_at).toLocaleString(), note.note));
    const share = facultyButton("Share this note with student", async () => {
      if (!window.confirm("Share this note with the student as a meeting note?")) return;
      share.disabled = true;
      try {
        await facultyRequest("/api/mentoring/messages", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ recipient_id: student.id, kind: "meeting_note", body: note.note })
        });
        share.textContent = "Shared with student";
        facultyStatus("Meeting note shared. The student will see it in their mentor inbox.");
      } catch (error) { share.disabled = false; facultyStatus(error.message); }
    });
    entry.append(share);
    panel.append(entry);
  });
}

function renderFacultyPriority() {
  const list = facultyById("faculty-priority-list");
  list.replaceChildren();
  const priority = facultyStudents.filter((student) => student.unread_requests ||
    facultyProjects.some((p) => p.student_id === student.id && ["At risk", "Needs attention"].includes(p.health)));
  if (!priority.length) {
    list.append(facultyElement("p", "faculty-muted", "No flagged projects or unread student messages right now."));
    return;
  }
  priority.forEach((student) => {
    const flagged = facultyProjects.filter((p) => p.student_id === student.id && ["At risk", "Needs attention"].includes(p.health));
    const button = facultyElement("a", "faculty-priority-chip");
    button.href = `/faculty/students/${student.id}`;
    button.append(facultyElement("strong", "", student.name),
      facultyElement("span", "", student.unread_requests ? `${student.unread_requests} unread message(s)` : flagged[0].health));
    list.append(button);
  });
}

function facultyProjectCard(project) {
  const card = facultyElement("article", "faculty-project");
  const heading = facultyElement("div", "faculty-project-heading");
  const badge = facultyElement("span", "faculty-badge", project.health);
  badge.dataset.health = project.health;
  heading.append(facultyElement("h4", "", project.title), badge);
  card.append(heading, facultyElement("p", "faculty-muted", project.domain));
  const counts = project.task_counts;
  card.append(facultyElement("p", "faculty-muted", project.completion_percentage === null
    ? "No task tracking yet"
    : `${project.completion_percentage}% complete · ${counts.completed}/${counts.total} tasks`));
  const track = facultyElement("div", "faculty-track");
  const fill = facultyElement("div", "faculty-fill");
  fill.style.width = `${project.completion_percentage || 0}%`;
  track.append(fill);
  card.append(track);
  const summary = facultyElement("div", "faculty-summary");
  summary.append(facultyElement("strong", "", "Mentor summary"), facultyElement("p", "", project.mentor_summary));
  card.append(summary);
  const details = facultyElement("details", "faculty-details");
  details.append(facultyElement("summary", "", "Project details and records"));
  const body = facultyElement("div", "faculty-detail-body");
  body.append(facultyDetail("Description", project.description),
    facultyDetail("Feasibility score", project.feasibility_score == null ? "" : `${project.feasibility_score}/100`),
    facultyDetail("Problem statement", project.scope.problem_statement),
    facultyDetail("Objectives", facultyListValue(project.scope.objectives)),
    facultyDetail("Scope", project.scope.project_scope),
    facultyDetail("Recommended technologies", facultyListValue(project.technology_stack.recommended_stack)),
    facultyDetail("Skill gaps", facultyListValue(project.technology_stack.skill_gaps)),
    facultyDetail("Risk assessment", project.risk_summary || project.risk_level));
  const tasks = facultyElement("ul", "faculty-task-list");
  project.tasks.forEach((task) => tasks.append(facultyElement("li", "",
    `Week ${task.week} · ${task.title} · ${task.status.replaceAll("_", " ")}`)));
  body.append(facultyElement("strong", "", "Timeline tasks"), tasks);
  project.weekly_updates.forEach((update) => body.append(facultyDetail(`Week ${update.week} update`,
    `Completed: ${update.completed || "Not recorded"}\nPending: ${update.pending || "Not recorded"}\nChallenges: ${update.challenges || "Not recorded"}\nComments: ${update.comments || "Not recorded"}`)));
  details.append(body);
  card.append(details);
  return card;
}

async function loadFacultyData(quiet = false) {
  quiet = quiet === true;
  if (facultyLoading) return;
  facultyLoading = true;
  if (!quiet) facultyStatus("Loading your supervision roster…");
  try {
    const data = await facultyRequest("/api/faculty/overview");
    const fingerprint = JSON.stringify(data);
    if (quiet && fingerprint === facultyFingerprint) return;
    if (quiet && document.activeElement?.matches("input, textarea, select")) return;
    facultyFingerprint = fingerprint;
    facultyStudents = data.students;
    facultyProjects = data.monitoring_projects;
    const detail = facultyById("faculty-student-detail");
    if (detail) {
      selectedFacultyStudent = Number(detail.dataset.studentId);
      renderFacultyStudent();
      facultyStatus("Student profile loaded.");
      return;
    }
    if (!facultyStudents.some((student) => student.id === selectedFacultyStudent))
      selectedFacultyStudent = facultyStudents[0]?.id ?? null;
    const stats = {
      "faculty-students": facultyStudents.length, "faculty-total": facultyProjects.length,
      "faculty-attention": facultyProjects.filter((p) => p.health === "Needs attention").length,
      "faculty-risk": facultyProjects.filter((p) => p.health === "At risk").length,
    };
    Object.entries(stats).forEach(([id, value]) => { facultyById(id).textContent = value; });
    renderFacultyCharts(data.analytics || {}, facultyProjects);
    populateFacultyChatSelectors();
    renderFacultyRoster();
    renderFacultyPriority();
      facultyStatus(`${facultyStudents.length} students in your roster.`);
  } catch (error) { if (!quiet) facultyStatus(error.message); }
  finally { facultyLoading = false; }
}

function facultySvgEl(tag, attrs = {}) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, String(v)));
  return el;
}

function renderFacultyCharts(analytics, projects) {
  renderHealthDonutChart(analytics, projects);
  renderProgressFeasibilityChart(analytics, projects);
  renderRiskDomainChart(analytics, projects);
  renderPipelineArchitectureDiagram(analytics, projects);
}

function renderHealthDonutChart(analytics, projects) {
  const container = facultyById("faculty-chart-health");
  if (!container) return;
  container.replaceChildren();
  const pill = facultyById("faculty-avg-completion-pill");
  if (pill) pill.textContent = `Avg progress: ${analytics.average_completion ?? 0}%`;

  const counts = analytics.health_counts || {
    "On track": projects.filter(p => p.health === "On track").length,
    "Needs attention": projects.filter(p => p.health === "Needs attention").length,
    "At risk": projects.filter(p => p.health === "At risk").length,
    "No tracking": projects.filter(p => !["On track", "Needs attention", "At risk"].includes(p.health)).length,
  };
  const segments = [
    ["On track", counts["On track"] || 0, "#34d399"],
    ["Needs attention", counts["Needs attention"] || 0, "#fbbf24"],
    ["At risk", counts["At risk"] || 0, "#fb7185"],
    ["No tracking", counts["No tracking"] || 0, "#64748b"],
  ];
  const total = segments.reduce((acc, s) => acc + s[1], 0);
  if (!total) {
    container.append(facultyElement("p", "faculty-empty", "Add supervised projects to visualize health distribution."));
    return;
  }

  const wrap = facultyElement("div", "faculty-donut-wrap");
  const svg = facultySvgEl("svg", { viewBox: "0 0 120 120", width: "136", height: "136", role: "img", "aria-label": "Project health donut chart" });
  const r = 44;
  const circ = 2 * Math.PI * r;
  let offset = 0;
  segments.forEach(([, val, color]) => {
    if (!val) return;
    const frac = val / total;
    const arc = facultySvgEl("circle", {
      cx: 60, cy: 60, r,
      fill: "none", stroke: color, "stroke-width": 16,
      "stroke-dasharray": `${frac * circ} ${circ}`,
      "stroke-dashoffset": -offset,
      transform: "rotate(-90 60 60)",
    });
    svg.append(arc);
    offset += frac * circ;
  });
  const centerNum = facultySvgEl("text", { x: 60, y: 58, "text-anchor": "middle", fill: "#f8fafc", "font-size": 20, "font-weight": 800 });
  centerNum.textContent = String(total);
  const centerLbl = facultySvgEl("text", { x: 60, y: 74, "text-anchor": "middle", fill: "#94a3b8", "font-size": 9 });
  centerLbl.textContent = "projects";
  svg.append(centerNum, centerLbl);

  const legend = facultyElement("div", "faculty-donut-legend");
  segments.forEach(([label, val, color]) => {
    const row = facultyElement("div", "faculty-legend-item");
    const dot = facultyElement("span", "faculty-legend-dot");
    dot.style.background = color;
    row.append(dot, facultyElement("span", "", `${label}: ${val} (${Math.round((val / total) * 100)}%)`));
    legend.append(row);
  });
  wrap.append(svg, legend);
  container.append(wrap);
}

function renderProgressFeasibilityChart(analytics, projects) {
  const container = facultyById("faculty-chart-progress");
  if (!container) return;
  container.replaceChildren();
  const fPill = facultyById("faculty-avg-feasibility-pill");
  if (fPill) fPill.textContent = `Avg feasibility: ${analytics.average_feasibility ?? 0}%`;

  const bars = Array.isArray(analytics.project_bars) && analytics.project_bars.length
    ? analytics.project_bars
    : projects.slice(0, 6).map(p => ({
        title: p.title, student_name: p.student_name,
        completion: p.completion_percentage || 0, feasibility: p.feasibility_score || 0,
      }));
  if (!bars.length) {
    container.append(facultyElement("p", "faculty-empty", "No project telemetry recorded yet."));
    return;
  }

  const legend = facultyElement("div", "faculty-donut-legend");
  legend.style.gridTemplateColumns = "repeat(2, max-content)";
  legend.style.display = "grid";
  legend.style.gap = "1rem";
  [["Task Completion %", "#2dd4bf"], ["Feasibility Score %", "#818cf8"]].forEach(([lbl, col]) => {
    const item = facultyElement("div", "faculty-legend-item");
    const dot = facultyElement("span", "faculty-legend-dot");
    dot.style.background = col;
    item.append(dot, facultyElement("span", "", lbl));
    legend.append(item);
  });
  container.append(legend);

  bars.slice(0, 5).forEach(b => {
    const row = facultyElement("div", "faculty-bar-row");
    const lbl = facultyElement("div", "faculty-bar-label");
    lbl.append(
      facultyElement("span", "", `${b.title} (${b.student_name})`),
      facultyElement("span", "", `${b.completion}% / ${b.feasibility}%`)
    );
    const pair = facultyElement("div", "faculty-bar-pair");
    const t1 = facultyElement("div", "faculty-bar-track");
    const f1 = facultyElement("div", "faculty-bar-fill-a");
    f1.style.width = `${Math.min(100, Math.max(0, b.completion))}%`;
    t1.append(f1);
    const t2 = facultyElement("div", "faculty-bar-track");
    const f2 = facultyElement("div", "faculty-bar-fill-b");
    f2.style.width = `${Math.min(100, Math.max(0, b.feasibility))}%`;
    t2.append(f2);
    pair.append(t1, t2);
    row.append(lbl, pair);
    container.append(row);
  });
}

function renderRiskDomainChart(analytics, projects) {
  const container = facultyById("faculty-chart-risks");
  if (!container) return;
  container.replaceChildren();
  const rCounts = analytics.risk_counts || {};
  const entries = [
    ["Critical", rCounts.Critical || 0, "#f43f5e"],
    ["High", rCounts.High || 0, "#fb923c"],
    ["Medium", rCounts.Medium || 0, "#fbbf24"],
    ["Low", rCounts.Low || 0, "#34d399"],
    ["Unassessed", rCounts.Unassessed || 0, "#64748b"],
  ];
  const maxVal = Math.max(1, ...entries.map(e => e[1]));
  if (!projects.length) {
    container.append(facultyElement("p", "faculty-empty", "No risk assessments across roster yet."));
    return;
  }
  entries.forEach(([label, count, color]) => {
    const row = facultyElement("div", "faculty-bar-row");
    const lbl = facultyElement("div", "faculty-bar-label");
    lbl.append(facultyElement("span", "", `${label} Risk`), facultyElement("span", "", `${count} project(s)`));
    const track = facultyElement("div", "faculty-bar-track");
    const fill = facultyElement("div", "faculty-bar-fill-a");
    fill.style.width = `${Math.round((count / maxVal) * 100)}%`;
    fill.style.background = color;
    track.append(fill);
    row.append(lbl, track);
    container.append(row);
  });
  const domains = Object.entries(analytics.domain_counts || {});
  if (domains.length) {
    const domWrap = facultyElement("div", "faculty-chat-suggestions");
    domains.slice(0, 5).forEach(([dom, cnt]) => {
      domWrap.append(facultyElement("span", "faculty-pill", `${dom}: ${cnt}`));
    });
    container.append(domWrap);
  }
}

function renderPipelineArchitectureDiagram(analytics, projects) {
  const container = facultyById("faculty-diagram-pipeline");
  if (!container) return;
  container.replaceChildren();
  const s = analytics.stage_counts || {};
  const total = projects.length;
  const stages = [
    ["1. Feasibility", `${s.Feasibility ?? 0}/${total}`],
    ["2. Scope", `${s.Scope ?? 0}/${total}`],
    ["3. Tech Stack", `${s["Tech Stack"] ?? 0}/${total}`],
    ["4. Timeline", `${s.Timeline ?? 0}/${total}`],
    ["5. Risk", `${s.Risk ?? 0}/${total}`],
    ["6. Tracking", `${s.Tracking ?? 0}/${total}`],
  ];
  const diag = facultyElement("div", "faculty-pipeline-diagram");
  stages.forEach(([name, ratio], idx) => {
    const node = facultyElement("div", "faculty-pipe-node");
    node.append(facultyElement("strong", "", name), facultyElement("span", "", ratio));
    diag.append(node);
    if (idx < stages.length - 1) diag.append(facultyElement("span", "faculty-pipe-arrow", "→"));
  });
  container.append(diag, facultyElement("p", "faculty-note", "Live pipeline completion across your supervised student projects."));
}

/* Faculty AI Co-Mentor Chat */
function populateFacultyChatSelectors() {
  const sSel = facultyById("faculty-chat-student");
  const pSel = facultyById("faculty-chat-project");
  if (!sSel || !pSel) return;
  const prevS = sSel.value;
  const prevP = pSel.value;
  sSel.replaceChildren(new Option("All supervised students", ""));
  facultyStudents.forEach(s => sSel.add(new Option(`${s.name} (${s.department || "Student"})`, String(s.id))));
  if (prevS) sSel.value = prevS;

  const filterProjects = () => {
    const sid = sSel.value;
    pSel.replaceChildren(new Option("All projects", ""));
    facultyProjects
      .filter(p => !sid || String(p.student_id) === sid)
      .forEach(p => pSel.add(new Option(`${p.title} (${p.student_name})`, String(p.id))));
    if (prevP && [...pSel.options].some(o => o.value === prevP)) pSel.value = prevP;
    updateOpenProjectChatLink();
  };
  sSel.onchange = filterProjects;
  pSel.onchange = updateOpenProjectChatLink;
  filterProjects();
}

function updateOpenProjectChatLink() {
  const pSel = facultyById("faculty-chat-project");
  const link = facultyById("faculty-open-project-chat");
  if (!pSel || !link) return;
  if (pSel.value) {
    link.href = `/project/${pSel.value}/chatbot`;
    link.classList.remove("hidden");
  } else {
    link.classList.add("hidden");
  }
}

function renderFacultyChatTokens(totals) {
  const el = facultyById("faculty-chat-token-summary");
  if (!el || !totals) return;
  const mods = Array.isArray(totals.models) && totals.models.length ? ` · ${totals.models.join(", ")}` : "";
  el.textContent = `Tokens: ${totals.prompt_tokens ?? 0} prompt · ${totals.response_tokens ?? 0} response (${totals.total_tokens ?? 0} total)${mods}`;
}

function appendFacultyChatMessage(role, content, usage = null) {
  const box = facultyById("faculty-chat-messages");
  if (!box) return;
  const bubble = facultyElement("div", `faculty-chat-msg ${role === "faculty" ? "faculty" : "assistant"}`);
  const body = facultyElement("div", "");
  body.style.whiteSpace = "pre-wrap";
  body.textContent = content;
  bubble.append(body);
  if (role !== "faculty" && usage && (usage.total_tokens || usage.prompt_tokens || usage.response_tokens)) {
    const meta = facultyElement("div", "faculty-chat-meta");
    meta.append(
      facultyElement("span", "", `Model: ${usage.model || "gemini"}`),
      facultyElement("span", "", `Prompt: ${usage.prompt_tokens ?? 0}`),
      facultyElement("span", "", `Response: ${usage.response_tokens ?? 0}`),
      facultyElement("span", "", `Total: ${usage.total_tokens ?? 0}`)
    );
    bubble.append(meta);
  }
  box.append(bubble);
  box.scrollTop = box.scrollHeight;
}

async function loadFacultyChatHistory() {
  const box = facultyById("faculty-chat-messages");
  if (!box) return;
  const data = await facultyRequest("/api/faculty/chat/history");
  box.replaceChildren();
  if (!data.history.length) {
    box.append(facultyElement("p", "faculty-muted", "Ask your AI Co-Mentor anything about student blockers, risk priorities, or mentoring check-ins."));
  } else {
    data.history.forEach(m => appendFacultyChatMessage(m.role, m.content, m.token_usage));
  }
  renderFacultyChatTokens(data.token_totals);
}

async function sendFacultyChatPrompt(question) {
  const input = facultyById("faculty-chat-input");
  const btn = facultyById("faculty-chat-send");
  const sid = facultyById("faculty-chat-student")?.value;
  const pid = facultyById("faculty-chat-project")?.value;
  const text = (question || input?.value || "").trim();
  if (!text) return;
  if (input) input.value = "";
  appendFacultyChatMessage("faculty", text);
  if (btn) { btn.disabled = true; btn.textContent = "Thinking…"; }
  try {
    const data = await facultyRequest("/api/faculty/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text,
        student_id: sid ? Number(sid) : null,
        project_id: pid ? Number(pid) : null,
      }),
    });
    appendFacultyChatMessage("assistant", data.response, data.token_usage);
    renderFacultyChatTokens(data.token_totals);
  } catch (error) {
    appendFacultyChatMessage("assistant", `Error: ${error.message}`);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Send Prompt →"; }
  }
}

/* Faculty Token Usage Monitor */
async function loadFacultyTokenSummary() {
  const data = await facultyRequest("/api/tokens/summary");
  const own = data.totals || {};
  const roster = data.roster_totals || {};
  const combinedTotal = (own.total_tokens || 0) + (roster.total_tokens || 0);

  const kpis = facultyById("faculty-token-kpis");
  if (kpis) {
    kpis.replaceChildren();
    [
      ["Your Advisor Tokens", `${own.total_tokens || 0}`],
      ["Supervised Cohort Tokens", `${roster.total_tokens || 0}`],
      ["Combined Total Tokens", `${combinedTotal}`],
      ["Total Logged Prompts", `${(own.calls || 0) + (roster.calls || 0)}`],
    ].forEach(([lbl, val]) => {
      const card = facultyElement("div", "faculty-kpi-card");
      card.append(facultyElement("span", "", lbl), facultyElement("strong", "", val));
      kpis.append(card);
    });
  }

  renderTokenFeatureBars(facultyById("faculty-chart-tokens-own"), data.by_feature || [], "No faculty prompt tokens logged yet.");
  renderTokenFeatureBars(facultyById("faculty-chart-tokens-roster"), data.roster_by_feature || [], "No student pipeline tokens logged yet.");

  const allLogs = [
    ...(data.recent_prompts || []).map(r => ({ ...r, scope: "Faculty" })),
    ...(data.roster_recent_prompts || []).map(r => ({ ...r, scope: "Student" })),
  ].sort((a, b) => String(b.created_at || "").localeCompare(String(a.created_at || ""))).slice(0, 20);

  const wrap = facultyById("faculty-token-table");
  if (!wrap) return;
  wrap.replaceChildren();
  if (!allLogs.length) {
    wrap.append(facultyElement("p", "faculty-empty", "No Gemini token logs recorded yet."));
    return;
  }
  const table = facultyElement("table", "faculty-token-table");
  table.innerHTML = "<thead><tr><th>Role</th><th>Feature</th><th>Prompt</th><th>Model</th><th>Prompt</th><th>Response</th><th>Total</th></tr></thead><tbody></tbody>";
  const tbody = table.querySelector("tbody");
  allLogs.forEach(item => {
    const tr = document.createElement("tr");
    [
      item.scope,
      item.feature_name,
      item.prompt_preview || "—",
      item.model,
      item.prompt_tokens,
      item.response_tokens,
      item.total_tokens,
    ].forEach(val => {
      const td = document.createElement("td");
      td.textContent = String(val ?? "");
      tr.append(td);
    });
    tbody.append(tr);
  });
  wrap.append(table);
}

function renderTokenFeatureBars(container, features, emptyMsg) {
  if (!container) return;
  container.replaceChildren();
  if (!features.length) {
    container.append(facultyElement("p", "faculty-empty", emptyMsg));
    return;
  }
  const maxTot = Math.max(1, ...features.map(f => f.total_tokens || 0));
  features.forEach(f => {
    const row = facultyElement("div", "faculty-bar-row");
    const lbl = facultyElement("div", "faculty-bar-label");
    lbl.append(
      facultyElement("span", "", `${f.feature} (${f.calls}x)`),
      facultyElement("span", "", `${f.prompt_tokens} in + ${f.response_tokens} out = ${f.total_tokens}`)
    );
    const track = facultyElement("div", "faculty-bar-track");
    const fill = facultyElement("div", "faculty-bar-fill-a");
    fill.style.width = `${Math.max(4, Math.round(((f.total_tokens || 0) / maxTot) * 100))}%`;
    track.append(fill);
    row.append(lbl, track);
    container.append(row);
  });
}

/* Pipeline QA Diagnostics & Deliverables */
async function runFacultyDiagnostics() {
  const btn = facultyById("btn-run-diagnostics");
  const out = facultyById("faculty-diagnostics-result");
  if (!out) return;
  if (btn) { btn.disabled = true; btn.textContent = "Running Checks…"; }
  try {
    const data = await facultyRequest("/api/faculty/diagnostics");
    out.replaceChildren();
    (data.checks || []).forEach(c => {
      const card = facultyElement("div", "faculty-diag-item");
      card.dataset.status = c.status;
      const badge = facultyElement("span", "faculty-pill", c.status.toUpperCase());
      card.append(facultyElement("strong", "", c.component), badge, facultyElement("p", "faculty-muted", c.detail));
      out.append(card);
    });
    facultyStatus(`Pipeline QA: ${data.summary?.passed ?? 0}/${data.summary?.total ?? 0} checks passed.`);
  } catch (error) {
    facultyStatus(error.message);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Run Pipeline Diagnostics"; }
  }
}

async function loadFacultyDeliverables() {
  const list = facultyById("faculty-deliverables-list");
  if (!list) return;
  const data = await facultyRequest("/api/faculty/deliverables");
  list.replaceChildren();
  (data.deliverables || []).forEach(d => {
    const card = facultyElement("div", "faculty-workspace-card");
    card.append(
      facultyElement("p", "faculty-eyebrow", d.filename),
      facultyElement("h4", "", d.title),
      facultyElement("p", "faculty-muted", d.description),
      facultyButton(d.available ? "Preview Document" : "Unavailable", () => openFacultyDeliverable(d.slug))
    );
    list.append(card);
  });
}

async function openFacultyDeliverable(slug) {
  const preview = facultyById("faculty-deliverable-preview");
  if (!preview) return;
  const data = await facultyRequest(`/api/faculty/deliverables/${slug}`);
  const d = data.deliverable;
  preview.replaceChildren();
  preview.classList.remove("hidden");
  const head = facultyElement("div", "faculty-toolbar");
  head.append(
    facultyElement("h4", "", d.title),
    facultyButton("Close", () => preview.classList.add("hidden"))
  );
  const pre = document.createElement("pre");
  pre.textContent = d.content || "";
  preview.append(head, pre);
}

function renderFacultyDirectory() {
  const list = facultyById("faculty-directory-list");
  const query = facultyById("faculty-directory-search").value.trim().toLowerCase();
  list.replaceChildren();
  const matches = facultyDirectory.filter((student) =>
    [student.name, student.department, student.roll_number].some((value) => value.toLowerCase().includes(query)));
  if (!matches.length) list.append(facultyElement("p", "faculty-empty", "No available students match."));
  matches.forEach((student) => {
    const row = facultyElement("div", "faculty-directory-row");
    row.append(facultyElement("span", "", [student.name, student.department, student.roll_number].filter(Boolean).join(" · ")),
      facultyButton("Add", async () => {
        try {
          await facultyRequest(`/api/faculty/students/${student.id}`, { method: "POST" });
          selectedFacultyStudent = student.id;
          facultyDirectory = facultyDirectory.filter((item) => item.id !== student.id);
          renderFacultyDirectory();
          await loadFacultyData();
          facultyStatus("Student added to your roster.");
        } catch (error) { facultyStatus(error.message); }
      }));
    list.append(row);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-faculty-icon]").forEach(slot => {
    slot.replaceChildren(facultySectionIcon(slot.dataset.facultyIcon));
  });
  document.querySelectorAll("[data-faculty-view]").forEach(button => {
    button.addEventListener("click", () => showFacultyView(button.dataset.facultyView));
  });
  facultyById("faculty-progress-refresh")?.addEventListener("click", () => loadFacultyData());
  facultyById("faculty-tokens-refresh")?.addEventListener("click", () => loadFacultyTokenSummary().catch(() => {}));
  facultyById("btn-run-diagnostics")?.addEventListener("click", () => runFacultyDiagnostics());
  facultyById("faculty-chat-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    sendFacultyChatPrompt();
  });
  document.querySelectorAll("[data-faculty-prompt]").forEach(btn => {
    btn.addEventListener("click", () => {
      sendFacultyChatPrompt(btn.dataset.facultyPrompt || btn.textContent);
    });
  });
  const refreshVisible = () => {
    const workspace = facultyById("view-faculty-workspace");
    const detail = facultyById("faculty-student-detail");
    if (!document.hidden && (detail || (workspace && !workspace.classList.contains("hidden"))))
      loadFacultyData(true);
  };
  window.addEventListener("focus", refreshVisible);
  document.addEventListener("visibilitychange", refreshVisible);
  window.setInterval(refreshVisible, 20000);
  if (facultyById("faculty-student-detail")) { loadFacultyData(); return; }
  if (!facultyById("faculty-refresh")) return;
  facultyById("faculty-refresh").addEventListener("click", loadFacultyData);
  facultyById("faculty-search").addEventListener("input", renderFacultyRoster);
  facultyById("faculty-directory-search")?.addEventListener("input", renderFacultyDirectory);
  facultyById("faculty-directory-toggle")?.addEventListener("click", async () => {
    const directory = facultyById("faculty-directory");
    directory.hidden = !directory.hidden;
    if (directory.hidden) return;
    try {
      facultyDirectory = (await facultyRequest("/api/faculty/student-directory")).students;
      renderFacultyDirectory();
    } catch (error) { facultyStatus(error.message); }
  });
});
