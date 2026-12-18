// Upvote button under blog posts. The count is kept by Abacus; which posts this
// reader has upvoted is remembered only in their own browser.
(function () {
  "use strict";

  var button = document.querySelector(".upvote");
  if (!button || !window.fetch) return;
  var countEl = button.querySelector(".upvote-count");
  var counter = button.getAttribute("data-counter");
  var api = "https://abacus.jasoncameron.dev/";
  var storeKey = "upvoted:" + counter;
  var count = 0;
  var voted = false;

  // Storage can be switched off (private windows, strict settings).
  try { voted = localStorage.getItem(storeKey) === "1"; } catch (e) {}

  function render() {
    var label = voted ? "Upvoted" : "Upvote this post";
    button.setAttribute("aria-pressed", String(voted));
    button.setAttribute("aria-label", label + " (" + count + ")");
    button.title = label;
    countEl.textContent = count;
  }

  function call(action) {
    return fetch(api + action + "/" + counter, { cache: "no-store", referrerPolicy: "no-referrer" })
      .then(function (res) {
        // A post nobody has upvoted yet has no counter.
        if (action === "get" && res.status === 404) return { value: 0 };
        if (!res.ok) throw new Error("Counter returned " + res.status);
        return res.json();
      })
      .then(function (data) { return Number(data.value) || 0; });
  }

  // The button stays hidden unless the counter answers, so an outage never
  // leaves a dead button on the page.
  call("get").then(function (value) {
    count = Math.max(value, voted ? 1 : 0);
    render();
    button.hidden = false;
  }).catch(function () {});

  button.addEventListener("click", function () {
    if (voted) return;
    var before = count;
    voted = true;
    count += 1;
    render();
    call("hit").then(function (value) {
      count = value;
      render();
      try { localStorage.setItem(storeKey, "1"); } catch (e) {}
    }).catch(function () {
      voted = false;
      count = before;
      render();
    });
  });
})();
