// Reusable quiz component.
// Usage: <div class="quiz" data-quiz></div> plus
// <script type="application/json" id="quiz-data">[{"q":"...","options":["a","b","c","d"],"correct":1,"why":"..."}]</script>
// Feedback shows right after each answer. Options should have equal length (see NOTES.md).
(function () {
  var root = document.querySelector("[data-quiz]");
  var dataEl = document.getElementById("quiz-data");
  if (!root || !dataEl) return;
  var items = JSON.parse(dataEl.textContent);
  var answered = 0, right = 0;
  var score = document.createElement("p");
  score.className = "score";
  items.forEach(function (item, qi) {
    var fs = document.createElement("fieldset");
    fs.className = "q";
    var p = document.createElement("p");
    p.textContent = (qi + 1) + ". " + item.q;
    fs.appendChild(p);
    var fb = document.createElement("p");
    fb.className = "fb";
    fb.setAttribute("aria-live", "polite");
    item.options.forEach(function (text, oi) {
      var label = document.createElement("label");
      var input = document.createElement("input");
      input.type = "radio";
      input.name = "q" + qi;
      input.addEventListener("change", function () {
        if (fs.dataset.done) return;
        fs.dataset.done = "1";
        answered++;
        var ok = oi === item.correct;
        if (ok) right++;
        label.classList.add(ok ? "right" : "wrong");
        fs.querySelectorAll("label")[item.correct].classList.add("right");
        fs.querySelectorAll("input").forEach(function (i) { i.disabled = true; });
        fb.className = "fb " + (ok ? "ok" : "bad");
        fb.textContent = (ok ? "Right. " : "Not this one. ") + item.why;
        if (answered === items.length) {
          score.textContent = "Score: " + right + " of " + items.length +
            ". Come back in two days and try again. Spacing builds long-term memory.";
        }
      });
      label.appendChild(input);
      label.appendChild(document.createTextNode(text));
      fs.appendChild(label);
    });
    fs.appendChild(fb);
    root.appendChild(fs);
  });
  root.appendChild(score);
})();
