// Paper favorites UI: plain JavaScript, no framework and no build step.
// See UI.md. Everything the page shows comes from our own API on the same domain.
"use strict";

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

const $ = (selector, root = document) => root.querySelector(selector);

// Build an element. Text always goes in with textContent (or as a text node),
// never innerHTML: titles come from OpenAlex and notes from users, so they must
// never be run as HTML.
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "text") node.textContent = value;
    else if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  for (const child of children) {
    if (child !== null && child !== undefined) node.append(child);
  }
  return node;
}

// ---------------------------------------------------------------------------
// Messages at the top of the page
// ---------------------------------------------------------------------------

let messageTimer;

function showMessage(text, kind = "ok") {
  const box = $("#message");
  box.replaceChildren(el("div", { class: kind === "error" ? "error" : "", text }));
  box.hidden = false;
  clearTimeout(messageTimer);
  messageTimer = setTimeout(() => (box.hidden = true), kind === "error" ? 8000 : 4000);
}

function showError(error) {
  // already handled (e.g. the session ended and we're back at login with a message)
  if (error.handled) return;
  showMessage(error.message, "error");
}

function clearMessage() {
  $("#message").hidden = true;
}

// ---------------------------------------------------------------------------
// Talking to the API
// ---------------------------------------------------------------------------

class ApiError extends Error {
  constructor(status, message, handled = false) {
    super(message);
    this.status = status;
    this.handled = handled;
  }
}

// 422 comes with the field errors, e.g. {"json": {"password": ["Shorter than minimum length 8."]}}.
// Turn them into one readable line.
function fieldErrors(data) {
  const lines = [];
  for (const fields of Object.values((data && data.errors) || {})) {
    for (const [field, problems] of Object.entries(fields)) {
      const text = Array.isArray(problems) ? problems.join(" ") : JSON.stringify(problems);
      lines.push(field === "_schema" ? text : `${field}: ${text}`);
    }
  }
  return lines.join(" ");
}

// Messages for the errors that aren't the user's fault. The API's own text
// (e.g. "External service returned HTTP 503.") is fine for developers but not
// for someone using the page.
const FRIENDLY_ERRORS = {
  429: "Too many requests in a short time. Please wait a minute and try again.",
  502: "OpenAlex (where the papers come from) has a problem right now. Please try again in a moment.",
  503: "The service is not available right now. Please try again in a moment.",
  504: "OpenAlex took too long to answer. Please try again.",
};

function errorText(status, data) {
  if (status === 422 && fieldErrors(data)) return fieldErrors(data);
  if (FRIENDLY_ERRORS[status]) return FRIENDLY_ERRORS[status];
  return (data && data.message) || `Something went wrong (error ${status}).`;
}

// Every call goes through here, so the token, the JSON and the errors are
// handled in one place. Errors become an ApiError with a message we can show.
async function api(method, path, body) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  // sessionStorage: the token is gone when the tab is closed (never in localStorage or the URL)
  const token = sessionStorage.getItem("token");
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }

  // the token expired (1 hour) or the account was deleted: back to the login screen
  if (response.status === 401 && token) {
    logout("Your session has ended, please log in again.");
    // handled: the caller stops, but the message above stays on screen
    throw new ApiError(401, "Please log in again.", true);
  }
  if (response.status === 204) return null;

  let data = null;
  try {
    data = await response.json();
  } catch {
    // not JSON, errorText falls back to the status code
  }
  if (!response.ok) throw new ApiError(response.status, errorText(response.status, data));
  return data;
}

// Run work() with the button disabled, so a double click doesn't send two
// requests (login, register and search are rate limited). Errors are shown.
async function busy(button, work) {
  button.disabled = true;
  try {
    await work();
  } catch (error) {
    showError(error);
  } finally {
    button.disabled = false;
  }
}

function onSubmit(form, handler) {
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    busy(form.querySelector('button[type="submit"]'), () => handler(new FormData(form)));
  });
}

// ---------------------------------------------------------------------------
// Screens
// ---------------------------------------------------------------------------

const state = { me: null, view: null };

// view name -> function that loads the data for that screen when it's opened
const loaders = {};

// each feature below adds a function here that wires up its buttons and forms
const setups = [];

function showView(name) {
  for (const section of document.querySelectorAll("[data-view]")) {
    section.hidden = section.dataset.view !== name;
  }
  for (const tab of document.querySelectorAll("[data-tab]")) {
    if (tab.dataset.tab === name) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  state.view = name;
  if (loaders[name]) loaders[name]().catch(showError);
}

// ---------------------------------------------------------------------------
// Logged in / logged out
// ---------------------------------------------------------------------------

function setLoggedIn(me) {
  state.me = me;
  $("#tabs").hidden = false;
  $("#who").hidden = false;
  $("#who-name").textContent = me.name;
  $("#who-private").hidden = !me.is_private;
  $("#admin-tab").hidden = me.role !== "admin";
}

function logout(message) {
  sessionStorage.removeItem("token");
  state.me = null;
  $("#tabs").hidden = true;
  $("#who").hidden = true;
  $("#admin-tab").hidden = true;
  showView("login");
  if (message) showMessage(message);
}

async function start() {
  for (const setup of setups) setup();
  $("#logout").addEventListener("click", () => logout("You are logged out."));
  for (const tab of document.querySelectorAll("[data-tab]")) {
    tab.addEventListener("click", () => {
      clearMessage();
      showView(tab.dataset.tab);
    });
  }

  // still logged in from before (same tab, token not expired yet)?
  if (sessionStorage.getItem("token")) {
    try {
      setLoggedIn(await api("GET", "/auth/me"));
      showView("search");
      return;
    } catch {
      // expired: api() already sent us back to the login screen
    }
  }
  showView("login");
}

// ---------------------------------------------------------------------------
// Login and register
// ---------------------------------------------------------------------------

async function login(email, password) {
  const { access_token: token } = await api("POST", "/auth/login", { email, password });
  sessionStorage.setItem("token", token);
  // /auth/me once, for our id, name, role and is_private
  setLoggedIn(await api("GET", "/auth/me"));
  // an old "wrong password" message shouldn't stay on screen after it worked
  clearMessage();
  showView("search");
}

// One form for both. Sign up shows the name field, asks for 8+ characters
// and lets the browser suggest a new password.
function setAuthMode(mode) {
  const form = $("#auth-form");
  const register = mode === "register";
  form.dataset.mode = mode;
  for (const tab of form.querySelectorAll("[role=tab]")) {
    tab.setAttribute("aria-selected", String(tab.dataset.mode === mode));
  }
  form.elements.name.closest("label").hidden = !register;
  form.elements.name.required = register;
  form.elements.password.autocomplete = register ? "new-password" : "current-password";
  if (register) form.elements.password.minLength = 8;
  else form.elements.password.removeAttribute("minlength");
  $("#auth-submit").textContent = register ? "Create account" : "Log in";
}

setups.push(() => {
  const form = $("#auth-form");
  for (const tab of form.querySelectorAll("[role=tab]")) {
    tab.addEventListener("click", () => {
      clearMessage();
      setAuthMode(tab.dataset.mode);
    });
  }

  onSubmit(form, async (data) => {
    const email = data.get("email");
    const password = data.get("password");
    if (form.dataset.mode === "register") {
      const name = data.get("name").trim();
      await api("POST", "/auth/register", { name, email, password });
      await login(email, password);
      showMessage(`Welcome, ${name}! Your account is public, you can change that in Settings.`);
    } else {
      await login(email, password);
    }
    form.reset();
    setAuthMode("login");
  });
});

// ---------------------------------------------------------------------------
// Settings: name and public/private (PATCH /me)
// ---------------------------------------------------------------------------

loaders.settings = async () => {
  const me = await api("GET", "/auth/me");
  setLoggedIn(me);
  const form = $("#settings-form");
  form.elements.name.value = me.name;
  form.elements.is_private.checked = me.is_private;
};

setups.push(() => {
  const form = $("#settings-form");
  onSubmit(form, async () => {
    const me = await api("PATCH", "/me", {
      name: form.elements.name.value.trim(),
      is_private: form.elements.is_private.checked,
    });
    setLoggedIn(me);
    showMessage(
      me.is_private
        ? "Saved. Your account is private: other users can't see your favorites and you're not listed in People."
        : "Saved. Your account is public: logged in users can see your favorites."
    );
  });
});

// ---------------------------------------------------------------------------
// Showing a paper (used by search, favorites and people)
// ---------------------------------------------------------------------------

function paperMeta(paper) {
  const parts = [];
  if (paper.publication_year) parts.push(String(paper.publication_year));
  if (paper.authors && paper.authors.length) {
    const names = paper.authors.slice(0, 3).join(", ");
    parts.push(paper.authors.length > 3 ? `${names} et al.` : names);
  }
  parts.push(`${paper.cited_by_count.toLocaleString()} citations`);
  return parts.join(" · ");
}

function paperItem(paper, ...extra) {
  return el(
    "li",
    {},
    el("div", { class: "title", text: paper.title }),
    el("div", { class: "meta", text: paperMeta(paper) }),
    ...extra
  );
}

// ---------------------------------------------------------------------------
// Search (GET /papers/search)
// ---------------------------------------------------------------------------

const PER_PAGE = 10;
// OpenAlex only lets you page through the first 10,000 results
const MAX_RESULTS = 10000;
const search = { q: "", page: 1, total: 0 };

function searchResultItem(paper) {
  const open = el("button", { type: "button", class: "small", text: "Open" });
  open.addEventListener("click", () => busy(open, () => openPaper(paper.id)));
  return paperItem(paper, el("div", { class: "row" }, open));
}

function lastPage() {
  return Math.max(1, Math.min(Math.ceil(search.total / PER_PAGE), Math.floor(MAX_RESULTS / PER_PAGE)));
}

function updatePager() {
  $("#search-pager").hidden = lastPage() <= 1;
  $("#page-label").textContent = `Page ${search.page} of ${lastPage().toLocaleString()}`;
  $("#prev-page").disabled = search.page <= 1;
  $("#next-page").disabled = search.page >= lastPage();
}

async function runSearch(page) {
  const params = new URLSearchParams({ q: search.q, page, per_page: PER_PAGE });
  const data = await api("GET", `/papers/search?${params}`);
  search.page = data.page;
  search.total = data.total;
  $("#search-results").replaceChildren(...data.results.map(searchResultItem));
  $("#search-info").textContent = data.total
    ? `${data.total.toLocaleString()} papers found for "${search.q}"`
    : `Nothing found for "${search.q}".`;
  updatePager();
}

async function goToPage(page) {
  // both buttons off while loading, so nobody clicks "Next" five times (search is rate limited)
  $("#prev-page").disabled = true;
  $("#next-page").disabled = true;
  try {
    await runSearch(page);
    window.scrollTo({ top: 0 });
  } catch (error) {
    showError(error);
    updatePager();
  }
}

setups.push(() => {
  // only search on Enter or the button, never while typing
  onSubmit($("#search-form"), async (data) => {
    search.q = data.get("q").trim();
    await runSearch(1);
  });
  $("#prev-page").addEventListener("click", () => goToPage(search.page - 1));
  $("#next-page").addEventListener("click", () => goToPage(search.page + 1));
});

// ---------------------------------------------------------------------------
// One paper (GET /papers/<id>) and adding it to favorites (POST /favorites)
// ---------------------------------------------------------------------------

// Only http(s) links become clickable. A "javascript:" link in outside data
// would run code when clicked, so anything else is left out.
function safeLink(url, text) {
  if (typeof url !== "string" || !/^https?:\/\//i.test(url)) return null;
  return el("a", { href: url, target: "_blank", rel: "noopener noreferrer", text });
}

function paperLinks(paper) {
  const links = [safeLink(paper.doi, "DOI"), safeLink(paper.open_access_url, "Free full text")].filter(Boolean);
  return links.flatMap((link, index) => (index ? [" · ", link] : [link]));
}

let openPaperId = null;

async function openPaper(id) {
  // comes from our cache if the paper was in the search results, so no extra OpenAlex call
  const paper = await api("GET", `/papers/${encodeURIComponent(id)}`);
  openPaperId = paper.id;
  $("#paper-title").textContent = paper.title;
  $("#paper-meta").textContent = [paper.publication_year, `${paper.cited_by_count.toLocaleString()} citations`, paper.id]
    .filter(Boolean)
    .join(" · ");
  $("#paper-authors").textContent = paper.authors.join(", ");
  $("#paper-links").replaceChildren(...paperLinks(paper));
  $("#paper-error").hidden = true;
  $("#paper-form").elements.note.value = "";
  $("#paper-dialog").showModal();
}

setups.push(() => {
  const form = $("#paper-form");
  form.addEventListener("submit", (event) => {
    // "Close" just lets the dialog close itself
    if (!event.submitter || event.submitter.value !== "save") return;
    event.preventDefault();
    const button = event.submitter;
    button.disabled = true;
    const note = form.elements.note.value.trim();
    api("POST", "/favorites", { paper_id: openPaperId, note: note || null })
      .then(() => {
        $("#paper-dialog").close();
        showMessage("Added to your favorites.");
      })
      .catch((error) => {
        // shown inside the dialog, e.g. 409 "You already saved this paper."
        $("#paper-error").textContent = error.message;
        $("#paper-error").hidden = false;
      })
      .finally(() => (button.disabled = false));
  });
});

// ---------------------------------------------------------------------------
// My favorites (GET /favorites, PATCH and DELETE /favorites/<id>)
// ---------------------------------------------------------------------------

function emptyItem(text) {
  return el("li", { class: "muted", text });
}

// The note is shown as text. "Edit note" swaps it for a textarea with Save
// and Cancel, so the list doesn't look like a big form.
function myFavoriteItem(favorite) {
  const noteText = el("p", { class: "note" });
  const showNote = () => {
    noteText.textContent = favorite.note || "No note yet.";
    noteText.classList.toggle("muted", !favorite.note);
  };
  showNote();

  const note = el("textarea", { maxlength: "500", rows: "3", "aria-label": "Note", placeholder: "Add a note" });
  const save = el("button", { type: "button", class: "small", text: "Save" });
  const cancel = el("button", { type: "button", class: "small", text: "Cancel" });
  const editor = el("div", { class: "editor", hidden: "" }, note, el("div", { class: "row" }, save, cancel));

  const edit = el("button", { type: "button", class: "small", text: "Edit note" });
  const remove = el("button", { type: "button", class: "small", text: "Remove" });
  const actions = el("div", { class: "row" }, edit, remove, ...paperLinks(favorite.paper));
  const item = paperItem(favorite.paper, noteText, editor, actions);

  const editing = (on) => {
    editor.hidden = !on;
    noteText.hidden = on;
    actions.hidden = on;
    if (on) {
      note.value = favorite.note || "";
      note.focus();
    }
  };
  edit.addEventListener("click", () => editing(true));
  cancel.addEventListener("click", () => editing(false));
  save.addEventListener("click", () =>
    busy(save, async () => {
      // an empty note is sent as null, which removes it
      const updated = await api("PATCH", `/favorites/${favorite.id}`, { note: note.value.trim() || null });
      favorite.note = updated.note;
      showNote();
      editing(false);
      showMessage("Note saved.");
    })
  );
  remove.addEventListener("click", () =>
    busy(remove, async () => {
      if (!window.confirm(`Remove "${favorite.paper.title}" from your favorites?`)) return;
      try {
        await api("DELETE", `/favorites/${favorite.id}`);
      } catch (error) {
        // 404: already deleted (e.g. in another tab), so it's gone either way
        if (error.status !== 404) throw error;
      }
      item.remove();
      if (!$("#favorites-list").children.length) {
        $("#favorites-list").append(emptyItem("Nothing saved yet. Search for a paper and add it."));
      }
      showMessage("Removed from your favorites.");
    })
  );
  return item;
}

loaders.favorites = async () => {
  const favorites = await api("GET", "/favorites");
  $("#favorites-list").replaceChildren(
    ...(favorites.length
      ? favorites.map(myFavoriteItem)
      : [emptyItem("Nothing saved yet. Search for a paper and add it.")])
  );
};

// ---------------------------------------------------------------------------
// Someone else's favorites (GET /users/<id>/favorites), read only
// ---------------------------------------------------------------------------

function otherFavoriteItem(favorite) {
  return paperItem(
    favorite.paper,
    favorite.note ? el("p", { class: "note", text: favorite.note }) : null,
    el("div", { class: "row" }, ...paperLinks(favorite.paper))
  );
}

// Used by People and by the admin tab. A private account gives 403, which is
// shown as a normal message: that's how private accounts are supposed to work.
async function showUserFavorites(user, title, list) {
  title.textContent = `${user.name}'s favorites`;
  list.replaceChildren(emptyItem("Loading..."));
  try {
    const favorites = await api("GET", `/users/${user.id}/favorites`);
    list.replaceChildren(...(favorites.length ? favorites.map(otherFavoriteItem) : [emptyItem("Nothing saved yet.")]));
  } catch (error) {
    if (error.status === 403) {
      list.replaceChildren(emptyItem(`${error.message} Only the owner and admins can see these favorites.`));
      return;
    }
    list.replaceChildren();
    throw error;
  }
}

// ---------------------------------------------------------------------------
// People (GET /users/public): public accounts, only id and name
// ---------------------------------------------------------------------------

loaders.people = async () => {
  const people = await api("GET", "/users/public");
  const list = $("#people-list");
  $("#person-title").textContent = "";
  $("#person-favorites").replaceChildren();

  if (!people.length) {
    list.replaceChildren(emptyItem("No public accounts yet."));
    return;
  }
  list.replaceChildren(
    ...people.map((person) => {
      const label = person.id === state.me.id ? `${person.name} (you)` : person.name;
      const item = el("li", { tabindex: "0", role: "button", text: label });
      const open = () => {
        for (const other of list.children) other.removeAttribute("aria-current");
        item.setAttribute("aria-current", "true");
        showUserFavorites(person, $("#person-title"), $("#person-favorites")).catch(showError);
      };
      item.addEventListener("click", open);
      item.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          open();
        }
      });
      return item;
    })
  );
};

// ---------------------------------------------------------------------------
// Admin (GET /users/): every account, private ones too
// The tab is only shown when /auth/me says role is admin. The API checks it
// again anyway, a normal user gets 403 from /users/.
// ---------------------------------------------------------------------------

loaders.admin = async () => {
  const users = await api("GET", "/users/");
  $("#admin-person-title").textContent = "";
  $("#admin-person-favorites").replaceChildren();
  $("#admin-users").replaceChildren(
    ...users.map((user) => {
      const open = el("button", { type: "button", class: "small", text: "Favorites" });
      open.addEventListener("click", () =>
        busy(open, () => showUserFavorites(user, $("#admin-person-title"), $("#admin-person-favorites")))
      );
      return el(
        "tr",
        {},
        el("td", { text: String(user.id) }),
        el("td", { text: user.name }),
        el("td", { text: user.email }),
        el("td", { text: user.role }),
        el("td", { text: user.is_private ? "private" : "public" }),
        el("td", {}, open)
      );
    })
  );
};

document.addEventListener("DOMContentLoaded", start);
