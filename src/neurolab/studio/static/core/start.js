"use strict"; NL.launch(decodeURIComponent(location.hash.slice(1))).catch(e => { document.getElementById("desk").append(NL.el("div", { class: "scroll" }, NL.el("p", {}, e.message))); });
