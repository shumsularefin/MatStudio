/* MatScreen Studio — front-end bootstrapper (no external libraries — works fully offline) */
"use strict";

(() => {
  const { esc, registerView, init } = window.Core;

  registerView({
    id: "guide",
    label: "Guide",
    icon: "book",
    group: "SYSTEM",
    render(root) {
      root.innerHTML = window.GUIDE_HTML || "";
    },
  });

  init().catch((e) => {
    document.body.innerHTML = `<pre style="padding:30px">MatScreen could not start: ${esc(e.message)}</pre>`;
  });
})();
