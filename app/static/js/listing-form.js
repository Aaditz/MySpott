/* MySpott: shows or hides the parts of the listing form that only apply to some answers
   (the kitchen questions are only for a 1RK). Without JavaScript everything stays visible, and
   the server ignores answers that do not apply. */
(function () {
  "use strict";

  function currentValue(form, name) {
    var control = form.elements[name];
    if (!control) {
      return "";
    }
    return control.value === undefined || control.value === null ? "" : String(control.value);
  }

  function refresh() {
    var nodes = document.querySelectorAll("[data-show-when]");
    Array.prototype.forEach.call(nodes, function (node) {
      var rule = node.getAttribute("data-show-when").split("=");
      var form = node.closest("form");
      if (!form || rule.length !== 2) {
        return;
      }
      node.hidden = currentValue(form, rule[0]) !== rule[1];
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (!document.querySelector("[data-show-when]")) {
      return;
    }
    refresh();
    document.addEventListener("change", refresh);
  });
})();