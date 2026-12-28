
const projectId = document.body.dataset.projectId;

const chatMessages = document.getElementById("chatMessages");
const chatForm = document.getElementById("chatForm");
const messageInput = document.getElementById("messageInput");
const sendButton = document.getElementById("sendButton");
const typingIndicator = document.getElementById("typingIndicator");
const welcomeMessage = document.getElementById("welcomeMessage");

const apiUrl = `/api/project/${projectId}/chat`;

let isSending = false;
let isLoadingHistory = false;
// Lightweight visual chat session management
const chatHistoryButton = document.getElementById("chatHistoryButton");
const chatSessionList = document.getElementById("chatSessionList");

let activeThreadId = null;
let chatThreads = [];
const projectSelect = document.getElementById("chatProjectSelect");
const threadUrl = `${apiUrl}/threads`;

async function chatWorkspaceRequest(url, options) {
    const response = await fetch(url, { cache: "no-store", ...options });
    const data = await response.json();
    if (!response.ok || !data.success) throw new Error(data.error || "Unable to load conversations.");
    return data;
}

function renderSessionList() {
    chatSessionList.replaceChildren();
    if (!chatThreads.length) {
        const empty = document.createElement("p");
        empty.className = "chat-thread-empty";
        empty.textContent = "No saved chats yet.";
        chatSessionList.append(empty);
        return;
    }
    let previousGroup = "";
    const today = new Date();
    chatThreads.forEach(thread => {
        const date = new Date(thread.updated_at);
        const age = (today - date) / 86400000;
        const group = date.toDateString() === today.toDateString() ? "Today"
            : age < 7 ? "Previous 7 days" : "Earlier";
        if (group !== previousGroup) {
            const heading = document.createElement("p");
            heading.className = "chat-thread-group";
            heading.textContent = group;
            chatSessionList.append(heading);
            previousGroup = group;
        }
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = thread.title;
        button.title = thread.title;
        button.setAttribute("aria-current", String(thread.id === activeThreadId));
        button.addEventListener("click", async () => {
            if (isSending || isLoadingHistory) return;
            if (activeThreadId !== thread.id) {
                activeDocumentId = null;
                clearAttachment();
            }
            activeThreadId = thread.id;
            await loadHistory();
            renderSessionList();
            if (window.matchMedia("(max-width: 949px)").matches || document.body.classList.contains("chat-embedded"))
                chatSessionList.hidden = true;
            chatHistoryButton.setAttribute("aria-expanded", String(!chatSessionList.hidden));
        });
        chatSessionList.append(button);
    });
}

async function refreshChatThreads(selectLatest = false) {
    const data = await chatWorkspaceRequest(threadUrl);
    chatThreads = data.threads;
    if (selectLatest && activeThreadId === null) activeThreadId = chatThreads[0]?.id ?? null;
    renderSessionList();
}

async function ensureChatThread(question) {
    if (activeThreadId !== null) return;
    const data = await chatWorkspaceRequest(threadUrl, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: question })
    });
    activeThreadId = data.thread.id;
    chatThreads.unshift(data.thread);
    renderSessionList();
}

chatHistoryButton.addEventListener("click", async () => {
    if (isSending) return;
    try {
        await refreshChatThreads();
        chatSessionList.hidden = !chatSessionList.hidden;
        chatHistoryButton.setAttribute("aria-expanded", String(!chatSessionList.hidden));
    } catch (error) { alert(error.message); }
});

newChatButton.addEventListener("click", () => {
    if (isSending || isLoadingHistory) return;
    activeThreadId = null;
    activeDocumentId = null;
    clearAttachment();
    chatMessages.querySelectorAll(".message").forEach(message => message.remove());
    welcomeMessage.hidden = false;
    chatSessionList.hidden = true;
    chatHistoryButton.setAttribute("aria-expanded", "false");
    renderSessionList();
    messageInput.focus();
});

async function initializeChatWorkspace() {
    if (projectSelect) {
        try {
            const data = await chatWorkspaceRequest("/api/chat-workspace/projects");
            projectSelect.replaceChildren();
            data.projects.forEach(project => {
                const option = document.createElement("option");
                option.value = project.id;
                option.textContent = project.title;
                option.selected = String(project.id) === String(projectId);
                projectSelect.append(option);
            });
        } catch (error) { console.error(error); }
        projectSelect.addEventListener("change", () => {
            if (isSending || isLoadingHistory) { projectSelect.value = projectId; return; }
            const id = projectSelect.value;
            const embedded = document.body.classList.contains("chat-embedded");
            if (embedded && window.parent !== window) {
                window.parent.postMessage({ type: "MENTOR_CHAT_PROJECT", projectId: id }, window.location.origin);
            }
            window.location.href = `/project/${encodeURIComponent(id)}/chatbot${embedded ? "?embedded=1" : ""}`;
        });
    }
    try { await refreshChatThreads(true); }
    catch (error) { console.error(error); }
    const compact = document.body.classList.contains("chat-embedded") || window.innerWidth < 950;
    chatSessionList.hidden = compact;
    chatHistoryButton.setAttribute("aria-expanded", String(!compact));
}

// Voice-to-text functionality

const micButton = document.getElementById("micButton");

const SpeechRecognition =
    window.SpeechRecognition ||
    window.webkitSpeechRecognition;

if (micButton && SpeechRecognition) {

    const recognition = new SpeechRecognition();

    recognition.lang = "en-IN";
    recognition.continuous = true;
    recognition.interimResults = true;

    let isRecording = false;
    let existingText = "";
    const micIcon = micButton.innerHTML;

    micButton.addEventListener("click", () => {

        if (isRecording) {
            recognition.stop();
            return;
        }

        existingText = messageInput.value.trim();

        try {
            recognition.start();
        } catch (error) {
            console.error("Voice input error:", error);
        }
    });

    recognition.onstart = () => {

        isRecording = true;

        micButton.classList.add("recording");
        micButton.textContent = "■";
        micButton.title = "Stop voice input";
        micButton.setAttribute("aria-label", "Stop voice input");
        micButton.setAttribute("aria-pressed", "true");

        messageInput.placeholder = "Listening...";
    };

    recognition.onresult = (event) => {

        let transcript = "";

        for (let i = 0; i < event.results.length; i++) {
            transcript += event.results[i][0].transcript + " ";
        }

        messageInput.value = (
            existingText + " " + transcript
        ).trim().slice(0, 5000);

        messageInput.dispatchEvent(
            new Event("input", { bubbles: true })
        );
    };

    recognition.onend = () => {

        isRecording = false;

        micButton.classList.remove("recording");
        micButton.innerHTML = micIcon;
        micButton.title = "Start voice input";
        micButton.setAttribute("aria-label", "Start voice input");
        micButton.setAttribute("aria-pressed", "false");

        messageInput.placeholder = "Ask your AI mentor...";
    };

    recognition.onerror = (event) => {

        console.error("Speech recognition:", event.error);

        if (event.error === "not-allowed") {
            alert("Please allow microphone access.");
        } else if (event.error !== "aborted") {
            alert("Voice input failed. Please try again.");
        }
    };

    chatForm.addEventListener("submit", () => {
        if (isRecording) {
            recognition.abort();
        }
    }, true);

} else if (micButton) {

    micButton.disabled = true;
    micButton.title = "Voice input is not supported in this browser";
}

// Scroll to the latest message

function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}


// Display a message

function updateTokenSummaryHeader(totals) {
    const el = document.getElementById("chatTokenSummary");
    if (!el || !totals) return;
    const p = Number(totals.prompt_tokens || 0);
    const r = Number(totals.response_tokens || 0);
    const t = Number(totals.total_tokens || (p + r));
    const models = Array.isArray(totals.models) && totals.models.length
        ? ` · ${totals.models.join(", ")}`
        : "";
    el.textContent = `Tokens: ${p} prompt · ${r} response (${t} total)${models}`;
}

function addMessage(role, content, tokenUsage = null, planAdjustment = null) {

    welcomeMessage.hidden = true;

    const message = document.createElement("div");

    message.className = role === "student"
        ? "message student"
        : "message assistant";

    const label = document.createElement("div");
    label.className = "message-label";

    label.textContent = role === "student"
        ? "You"
        : "Mentora AI";

    const body = document.createElement("div");
    body.className = "message-content";

    if (
        role === "assistant" &&
        window.marked &&
        window.DOMPurify
    ) {
        body.innerHTML = DOMPurify.sanitize(
            marked.parse(content),
            {
                FORBID_TAGS: ["img", "iframe", "form", "style"],
                FORBID_ATTR: ["style"]
            }
        );
    } else {
        body.textContent = content;
        body.style.whiteSpace = "pre-wrap";
    }

        if (role === "assistant") {

        const sourceHeading = Array.from(
            body.querySelectorAll("h1, h2, h3, h4, h5, h6")
        ).find(element =>
            /^sources\s*:?\s*$/i.test(
                element.textContent.trim()
            )
        );

        if (sourceHeading) {

            const details = document.createElement("details");
            details.className = "chat-sources";

            const summary = document.createElement("summary");
            summary.textContent = "View sources";

            details.appendChild(summary);

            let next = sourceHeading.nextSibling;

            while (next) {
                const current = next;
                next = next.nextSibling;
                details.appendChild(current);
            }

            sourceHeading.replaceWith(details);
        }
    }

    message.appendChild(label);
    message.appendChild(body);

    if (role === "assistant" && tokenUsage && (tokenUsage.total_tokens || tokenUsage.prompt_tokens || tokenUsage.response_tokens)) {
        const meta = document.createElement("div");
        meta.className = "message-meta";
        const modelSpan = document.createElement("span");
        modelSpan.textContent = `Model: ${tokenUsage.model || "gemini"}`;
        const promptSpan = document.createElement("span");
        promptSpan.textContent = `Prompt: ${tokenUsage.prompt_tokens ?? 0} tokens`;
        const respSpan = document.createElement("span");
        respSpan.textContent = `Response: ${tokenUsage.response_tokens ?? 0} tokens`;
        const totalSpan = document.createElement("span");
        totalSpan.textContent = `Total: ${tokenUsage.total_tokens ?? 0} tokens`;
        meta.append(modelSpan, promptSpan, respSpan, totalSpan);
        message.appendChild(meta);
    }

    if (role === "assistant" && planAdjustment && planAdjustment.adjustment_applied) {
        const notice = document.createElement("div");
        notice.className = "plan-adjustment-pill";
        notice.textContent = `Adaptive Plan Updated (${planAdjustment.schedule_health || "Adjusted"}): ${planAdjustment.trigger_reason || "Timeline adjusted based on your check-in."}`;
        message.appendChild(notice);
    }

    chatMessages.appendChild(message);

    scrollToBottom();

    return message;
}


function createActionButton(label) {

    const button = document.createElement("button");

    button.type = "button";
    button.textContent = label;

    button.style.cssText = `
        padding: 10px 16px;
        margin: 8px 8px 0 0;
        border: none;
        border-radius: 8px;
        background: #4f46e5;
        color: white;
        cursor: pointer;
        font-weight: 600;
    `;

    return button;
}


function formatReport(value, depth = 0) {

    const formatTitle = (key) =>
        key.replace(/_/g, " ")
            .replace(/\b\w/g, char => char.toUpperCase());

    if (value === null || value === undefined) {
        return "";
    }

    if (Array.isArray(value)) {

        return value.map(item => {

            if (typeof item === "object" && item !== null) {
                return formatReport(item, depth + 1);
            }

            return "- " + String(item);

        }).filter(Boolean).join("\n");
    }

    if (typeof value === "object") {

        // Specialized timeline formatting
        if (Array.isArray(value.weeks)) {

            const sections = [];

            sections.push(
                "### Project Timeline\n\n" +
                "**Duration:** " + value.duration_weeks +
                " weeks"
            );

            if (value.summary) {
                sections.push(value.summary);
            }

            for (const week of value.weeks) {

                const lines = [
                    "### Week " + week.week_number +
                    " — " + week.title
                ];

                if (week.duration_days) {
                    lines.push(
                        "**Duration:** " +
                        week.duration_days + " days"
                    );
                }

                if (week.tasks?.length) {
                    lines.push(
                        "**Tasks**\n" +
                        week.tasks.map(task =>
                            "- " + task
                        ).join("\n")
                    );
                }

                if (week.deliverables?.length) {
                    lines.push(
                        "**Deliverables**\n" +
                        week.deliverables.map(item =>
                            "- " + item
                        ).join("\n")
                    );
                }

                if (week.dependencies?.length) {
                    lines.push(
                        "**Depends on weeks:** " +
                        week.dependencies.join(", ")
                    );
                }

                sections.push(lines.join("\n\n"));
            }

            if (value.assumptions?.length) {
                sections.push(
                    "### Assumptions\n\n" +
                    formatReport(value.assumptions)
                );
            }

            return sections.join("\n\n---\n\n");
        }

        // Compact formatting for other reports
        return Object.entries(value)

            .filter(([key, item]) =>
                ![
                    "generated_by",
                    "generated_at",
                    "model",
                    "reasoning_trace"
                ].includes(key) &&
                item !== null &&
                item !== undefined &&
                item !== "" &&
                !(Array.isArray(item) && !item.length)
            )

            .map(([key, item]) => {

                const title = formatTitle(key);

                if (typeof item !== "object") {
                    return "**" + title + ":** " +
                        String(item);
                }

                const content = formatReport(
                    item, depth + 1
                );

                return content
                    ? "**" + title + "**\n\n" + content
                    : "";

            }).filter(Boolean).join("\n\n");
    }

    return String(value);
}


function addPreview(container, title, content) {

    const details = document.createElement("details");
    details.style.marginTop = "12px";

    const summary = document.createElement("summary");
    summary.textContent = title;
    summary.style.cursor = "pointer";
    summary.style.fontWeight = "600";

    const body = document.createElement("div");
    body.className = "chatbot-report-preview";

    body.style.cssText = `
        max-height: 350px;
        overflow-y: auto;
        padding: 12px;
        overflow-wrap: anywhere;
    `;

    if (window.marked && window.DOMPurify) {

        body.innerHTML = DOMPurify.sanitize(
            marked.parse(content),
            {
                FORBID_TAGS: ["img", "iframe", "form", "style"],
                FORBID_ATTR: ["style"]
            }
        );

    } else {

        body.textContent = content;
        body.style.whiteSpace = "pre-wrap";

    }

    details.appendChild(summary);
    details.appendChild(body);

    container.appendChild(details);

    return details;
}


function renderConfirmation(container, data) {

    const reportNames = {
        timeline: "Timeline",
        scope_report: "Project Scope",
        technology_stack_report: "Technology Stack",
        feasibility_report: "Feasibility Assessment",
        skill_assessment: "Skill Assessment",
        risk_assessment: "Risk Assessment",
        learning_path: "Learning Path",
        reopen_tasks: "Reopen Completed Tasks"
    };

    const getReportName = (name) =>
        reportNames[name] || name;

    addPreview(
        container,
        "Requested revision: " +
            getReportName(data.report_type),
        formatReport(data.preview)
    ).open = true;

    const relatedReports = data.related_reports || {};
    const impact = data.impact_analysis || {};

    if (impact.summary) {

        addPreview(
            container,
            "Impact analysis",
            impact.summary
        ).open = true;
    }

    for (const [name, report] of Object.entries(
        relatedReports
    )) {

        addPreview(
            container,
            "Related revision: " + getReportName(name),
            formatReport(report)
        );
    }

    if (
        data.report_type === "timeline" ||
        Object.prototype.hasOwnProperty.call(
            relatedReports, "timeline"
        )
    ) {

        addPreview(
            container,
            "Progress tracker changes",
            "The progress tracker will synchronize with " +
            "the revised timeline after confirmation. " +
            "Completed tasks will be preserved. " +
            "Affected pending tasks may be replaced, " +
            "and new tasks may be added."
        );
    }

    const pendingReviews = impact.pending_reviews || [];

    if (pendingReviews.length > 0) {

        addPreview(
            container,
            "Components requiring further review",
            pendingReviews.map(item =>
                "- " + getReportName(item.report_type) +
                ": " + item.reason
            ).join("\n\n")
        ).open = true;
    }

    const optionalReviews = impact.optional_reviews || [];

    if (optionalReviews.length > 0) {

        addPreview(
            container,
            "Optional recommendations",
            optionalReviews.map(item =>
                "- " + getReportName(item.report_type) +
                ": " + item.reason
            ).join("\n\n")
        );
    }

    const confirmButton = createActionButton("Confirm changes");
    const cancelButton = createActionButton("Cancel");

    cancelButton.style.background = "#64748b";
    if (!data.requires_confirmation) {
        return;
    }
    container.appendChild(confirmButton);
    container.appendChild(cancelButton);

    async function resolveRevision(approved) {

        if (isSending) return;

        isSending = true;

        confirmButton.disabled = true;
        cancelButton.disabled = true;
        sendButton.disabled = true;

        let resolved = false;

        try {

            const response = await fetch(apiUrl, {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    message: approved
                        ? "Confirm revision"
                        : "Cancel revision",
                    confirmation_id: data.confirmation_id,
                    thread_id: activeThreadId,
                    approved: approved
                })

            });

            const result = await response.json();

            if (!response.ok || !result.success) {
                throw new Error(
                    result.error || "Revision failed"
                );
            }

            resolved = true;

            addMessage(
                "student",
                approved
                    ? "Confirm revision"
                    : "Cancel revision"
            );

            addMessage("assistant", result.response);

            confirmButton.remove();
            cancelButton.remove();

            const status = document.createElement("p");

            status.textContent = approved
                ? "Revision confirmed"
                : "Revision cancelled";

            status.style.fontWeight = "600";
            status.style.marginTop = "10px";

            container.appendChild(status);

        } catch (error) {

            alert(error.message);

        } finally {

            isSending = false;
            sendButton.disabled = false;

            if (!resolved) {
                confirmButton.disabled = false;
                cancelButton.disabled = false;
            }

            scrollToBottom();
        }
    }

    confirmButton.addEventListener("click", () => {
        resolveRevision(true);
    });

    cancelButton.addEventListener("click", () => {
        resolveRevision(false);
    });
}


function renderDocument(container, data) {

    const documentData = data.document;

    addPreview(
        container,
        "View generated document",
        documentData.content_markdown || ""
    );

    const downloadButton = createActionButton("Download PDF");

    container.appendChild(downloadButton);

    downloadButton.addEventListener("click", async () => {

        downloadButton.disabled = true;
        downloadButton.textContent = "Generating PDF...";

        try {

            const response = await fetch(data.pdf_url, {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    title: documentData.title,
                    content_markdown:
                        documentData.content_markdown
                })

            });

            if (!response.ok) {

                const errorData = await response.json()
                    .catch(() => ({}));

                throw new Error(
                    errorData.error || "PDF download failed"
                );
            }

            const blob = await response.blob();

            const url = URL.createObjectURL(blob);

            const link = document.createElement("a");

            link.href = url;

            link.download =
                `${data.document_type || "project_document"}.pdf`;

            document.body.appendChild(link);

            link.click();
            link.remove();

            setTimeout(() => {
                URL.revokeObjectURL(url);
            }, 1000);

        } catch (error) {

            alert(error.message);

        } finally {

            downloadButton.disabled = false;
            downloadButton.textContent = "Download PDF";

        }
    });
}


function renderChatActions(container, data) {

    if (
        data.confirmation_id &&
        data.preview
    ) {

        renderConfirmation(container, data);

    }

    if (data.document && data.pdf_url) {

        renderDocument(container, data);

    }

    scrollToBottom();
}

// Load saved conversation history

async function requestWeeklyCheckin() {

    try {

        const response = await fetch(
            `${apiUrl}/weekly-checkin`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                }
            }
        );

        const data = await response.json();

        if (response.ok && data.success && data.generated) {
            await refreshChatThreads(activeThreadId === null);
            await loadHistory();
        }

    } catch (error) {

        console.error(
            "Weekly check-in failed:",
            error
        );

    }
}
async function loadHistory() {
    if (isSending || isLoadingHistory) return false;
    isLoadingHistory = true;
    sendButton.disabled = true;
    try {
        const data = activeThreadId === null ? { history: [] }
            : await chatWorkspaceRequest(`${threadUrl}/${activeThreadId}`);
        activeDocumentId = data.active_document_id ?? null;
        chatMessages.querySelectorAll(".message").forEach(message => message.remove());
        welcomeMessage.hidden = data.history.length > 0;
        data.history.forEach(message => {
            const element = addMessage(message.role, message.content, message.token_usage || null);
            if (message.actions) {
                renderChatActions(element, message.actions);
                if (message.actions.revision_status) {
                    const status = document.createElement("p");
                    status.textContent = message.actions.revision_status;
                    element.appendChild(status);
                }
            }
        });
        if (data.token_totals) {
            updateTokenSummaryHeader(data.token_totals);
        } else if (activeThreadId === null) {
            updateTokenSummaryHeader({ prompt_tokens: 0, response_tokens: 0, total_tokens: 0, models: [] });
        }
        return true;
    } catch (error) {
        console.error(error);
        alert("Unable to load this conversation.");
        return false;
    } finally {
        isLoadingHistory = false;
        sendButton.disabled = isSending;
    }
}

// Send a message to the chatbot

async function sendMessage() {

    const question = messageInput.value.trim();

    if (!question || isSending || sendButton.disabled) {
        return;
    }

    isSending = true;

    let uploadedPDF = null;

    if (pendingPDF) {

        if (!confirm(
            "Relevant text from this PDF may be processed by Gemini AI. Continue?"
        )) {
            isSending = false;
            return;
        }

        sendButton.disabled = true;
        attachButton.disabled = true;
        removeAttachment.disabled = true;
        messageInput.disabled = true;
        typingIndicator.hidden = false;

        try {

            uploadedPDF = await uploadPendingPDF(pendingPDF);
            activeDocumentId = uploadedPDF.id;
            clearAttachment();

        } catch (error) {

            alert(error.message);
            return;

        } finally {

            isSending = false;
            sendButton.disabled = false;
            attachButton.disabled = false;
            removeAttachment.disabled = false;
            messageInput.disabled = false;
            typingIndicator.hidden = true;
        }
    }

    isSending = true;

    const studentMessage = addMessage("student", question);

    if (uploadedPDF) {

        const card = document.createElement("div");
        card.className = "pdf-attachment-card sent-pdf";

        const icon = document.createElement("div");
        icon.className = "pdf-file-icon";
        icon.textContent = "PDF";

        const info = document.createElement("div");
        info.className = "pdf-file-info";

        const name = document.createElement("span");
        name.textContent = uploadedPDF.filename;

        const details = document.createElement("small");
        details.textContent = `PDF · ${uploadedPDF.pages} pages`;

        info.append(name, details);
        card.append(icon, info);

        const content = studentMessage.querySelector(".message-content");

        if (content) {
            content.prepend(card);
        } else {
            studentMessage.prepend(card);
        }
    }



    messageInput.value = "";
    messageInput.style.height = "auto";

    sendButton.disabled = true;
    messageInput.disabled = true;

    typingIndicator.hidden = false;

    scrollToBottom();

    try {
        await ensureChatThread(question);

        const response = await fetch(apiUrl, {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                message: question,
                thread_id: activeThreadId,
                document_id: activeDocumentId
            })

        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(
                data.error || "Unable to get a response"
            );
        }

        const assistantMessage = addMessage(
    "assistant",
    data.response,
    data.token_usage || null,
    data.plan_adjustment || null
);
if (data.token_totals) {
    updateTokenSummaryHeader(data.token_totals);
}

renderChatActions(assistantMessage, data);
        refreshChatThreads().catch(error => console.error("Could not refresh chat list", error));

    } catch (error) {

        console.error(error);

        studentMessage.remove();

        messageInput.value = question;

        alert(
            "Unable to confirm your message was saved. " +
            "Refresh to check history before retrying."
        );

    } finally {

        isSending = false;

        typingIndicator.hidden = true;

        sendButton.disabled = false;
        messageInput.disabled = false;

        messageInput.focus();

        scrollToBottom();

    }
}


// Send button

chatForm.addEventListener("submit", function (event) {

    event.preventDefault();

    sendMessage();

});


// Enter to send, Shift + Enter for a new line

messageInput.addEventListener("keydown", function (event) {

    if (
        event.key === "Enter" &&
        !event.shiftKey &&
        !event.isComposing
    ) {

        event.preventDefault();

        sendMessage();

    }

});


// Automatically resize the input box

messageInput.addEventListener("input", function () {

    this.style.height = "auto";

    this.style.height = Math.min(
        this.scrollHeight,
        150
    ) + "px";

});


// Suggested questions

document.querySelectorAll(".suggestion").forEach(button => {

    button.addEventListener("click", function () {

        if (isSending || sendButton.disabled) {
            return;
        }

        messageInput.value = this.textContent.trim();

        sendMessage();

    });

});


// Load conversations when the page opens

async function initializeChatbot() {

    await initializeChatWorkspace();
    await loadHistory();

    await requestWeeklyCheckin();

}

initializeChatbot();
window.addEventListener("message", event => {

    if (event.origin !== window.location.origin) return;

    if (
        event.data?.type === "MENTOR_REFRESH_HISTORY" &&
        String(event.data.projectId) === String(projectId)
    ) {
        loadHistory();
    }
});

window.addEventListener("focus", () => {
    loadHistory();
});

window.addEventListener("pageshow", event => {
    if (event.persisted) {
        loadHistory();
    }
});

const attachButton = document.getElementById("attachButton");
const pdfInput = document.getElementById("pdfInput");
const attachButtonMarkup = attachButton.innerHTML;

const attachmentPreview = document.getElementById("attachmentPreview");
const attachmentName = document.getElementById("attachmentName");
const attachmentSize = document.getElementById("attachmentSize");
const removeAttachment = document.getElementById("removeAttachment");

let pendingPDF = null;
let activeDocumentId = null;

function clearAttachment() {
    pendingPDF = null;
    pdfInput.value = "";
    attachmentPreview.hidden = true;
    messageInput.placeholder = "Ask your AI mentor...";
}

attachButton.addEventListener("click", () => {
    if (!isSending) {
        pdfInput.click();
    }
});

pdfInput.addEventListener("change", () => {

    const file = pdfInput.files[0];

    if (!file || isSending) return;

    pdfInput.value = "";

    if (!file.name.toLowerCase().endsWith(".pdf")) {
        alert("Please select a PDF file.");
        return;
    }

    if (file.size > 10 * 1024 * 1024) {
        alert("Maximum PDF size is 10 MB.");
        return;
    }

    pendingPDF = file;

    attachmentName.textContent = file.name;

    attachmentSize.textContent =
        `PDF · ${(file.size / 1024).toFixed(1)} KB`;

    attachmentPreview.hidden = false;

    messageInput.placeholder = "Ask a question about your PDF...";
    messageInput.focus();
});

removeAttachment.addEventListener("click", () => {
    if (!isSending) {
        clearAttachment();
    }
});

async function uploadPendingPDF(file) {

    const formData = new FormData();
    formData.append("file", file);

    const response = await fetch(`${apiUrl}/upload`, {
        method: "POST",
        body: formData
    });

    const data = await response.json();

    if (!response.ok || !data.success) {
        throw new Error(data.error || "PDF upload failed");
    }

    return data.document;
}
