(function () {
  var toggleBtn = document.getElementById('theme-toggle');
  if (toggleBtn) {
    toggleBtn.addEventListener('click', function () {
      var current = document.documentElement.getAttribute('data-theme') || 'light';
      var next = current === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      localStorage.setItem('theme', next);
    });
  }

  var form = document.getElementById('search-form');
  var submitBtn = document.getElementById('submit-btn');
  var spinner = document.getElementById('submit-spinner');
  var btnLabel = document.getElementById('submit-label');
  var input = document.getElementById('movie_name');
  var dropdown = document.getElementById('suggestions-dropdown');

  if (form && submitBtn) {
    form.addEventListener('submit', function () {
      if (input && !input.value.trim()) {
        return;
      }
      submitBtn.disabled = true;
      if (spinner) spinner.hidden = false;
      if (btnLabel) btnLabel.textContent = 'Mencari...';
    });
  }

  var chips = document.querySelectorAll('.chip[data-movie]');
  chips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      if (!input || !form) return;
      input.value = chip.getAttribute('data-movie') || '';
      form.requestSubmit ? form.requestSubmit() : form.submit();
    });
  });

  if (input && dropdown) {
    var debounceTimer = null;
    var activeIndex = -1;
    var items = [];

    function hideDropdown() {
      dropdown.hidden = true;
      dropdown.innerHTML = '';
      activeIndex = -1;
      items = [];
    }

    function renderSuggestions(list) {
      dropdown.innerHTML = '';
      items = list || [];
      activeIndex = -1;
      if (!items.length) {
        dropdown.hidden = true;
        return;
      }
      items.forEach(function (title) {
        var li = document.createElement('li');
        li.className = 'suggestion-item';
        li.setAttribute('role', 'option');
        li.textContent = title;
        li.addEventListener('mousedown', function (e) {
          e.preventDefault();
          input.value = title;
          hideDropdown();
          if (form) {
            form.requestSubmit ? form.requestSubmit() : form.submit();
          }
        });
        dropdown.appendChild(li);
      });
      dropdown.hidden = false;
    }

    input.addEventListener('input', function () {
      var val = input.value.trim();
      clearTimeout(debounceTimer);
      if (val.length < 2) {
        hideDropdown();
        return;
      }
      debounceTimer = setTimeout(function () {
        fetch('/api/suggest?q=' + encodeURIComponent(val))
          .then(function (res) { return res.ok ? res.json() : { suggestions: [] }; })
          .then(function (data) { renderSuggestions(data.suggestions); })
          .catch(function () { hideDropdown(); });
      }, 180);
    });

    input.addEventListener('keydown', function (e) {
      if (dropdown.hidden || !items.length) return;
      var optionEls = dropdown.querySelectorAll('.suggestion-item');
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        activeIndex = (activeIndex + 1) % optionEls.length;
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        activeIndex = (activeIndex - 1 + optionEls.length) % optionEls.length;
      } else if (e.key === 'Enter' && activeIndex >= 0) {
        e.preventDefault();
        input.value = items[activeIndex];
        hideDropdown();
        if (form) {
          form.requestSubmit ? form.requestSubmit() : form.submit();
        }
        return;
      } else if (e.key === 'Escape') {
        hideDropdown();
        return;
      } else {
        return;
      }
      optionEls.forEach(function (el, idx) {
        el.classList.toggle('active', idx === activeIndex);
      });
    });

    document.addEventListener('click', function (e) {
      if (!dropdown.contains(e.target) && e.target !== input) {
        hideDropdown();
      }
    });
  }
})();
