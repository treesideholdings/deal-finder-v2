/* Mobile swipe-to-triage gesture. Swipe right = advance stage, left = pass.
   Posts to /m/triage/<id> with action. Works with touch + mouse drag. */
(function () {
  function initSwipe() {
    var stack = document.getElementById('feed-stack');
    if (!stack) return;

    function topCard() {
      var cards = stack.querySelectorAll('.swipe-card');
      return cards.length ? cards[cards.length - 1] : null;
    }

    function bind(card) {
      if (!card || card._bound) return;
      card._bound = true;
      var startX = 0, startY = 0, dx = 0, dragging = false;
      var likeHint = card.querySelector('.swipe-hint.like');
      var passHint = card.querySelector('.swipe-hint.pass');

      function down(x, y) { startX = x; startY = y; dragging = true; card.style.transition = 'none'; }
      function move(x, y) {
        if (!dragging) return;
        dx = x - startX;
        var rot = dx / 18;
        card.style.transform = 'translateX(' + dx + 'px) rotate(' + rot + 'deg)';
        if (likeHint) likeHint.style.opacity = dx > 40 ? Math.min(1, dx / 120) : 0;
        if (passHint) passHint.style.opacity = dx < -40 ? Math.min(1, -dx / 120) : 0;
      }
      function up() {
        if (!dragging) return;
        dragging = false;
        card.style.transition = 'transform .3s cubic-bezier(.16,1,.3,1)';
        var threshold = 110;
        if (dx > threshold) { commit(card, 'like', 600); }
        else if (dx < -threshold) { commit(card, 'pass', -600); }
        else {
          card.style.transform = '';
          if (likeHint) likeHint.style.opacity = 0;
          if (passHint) passHint.style.opacity = 0;
        }
        dx = 0;
      }

      card.addEventListener('touchstart', function (e) { down(e.touches[0].clientX, e.touches[0].clientY); }, { passive: true });
      card.addEventListener('touchmove', function (e) { move(e.touches[0].clientX, e.touches[0].clientY); }, { passive: true });
      card.addEventListener('touchend', up);
      card.addEventListener('mousedown', function (e) { down(e.clientX, e.clientY); });
      window.addEventListener('mousemove', function (e) { if (dragging) move(e.clientX, e.clientY); });
      window.addEventListener('mouseup', up);
    }

    function commit(card, action, flyX) {
      var id = card.getAttribute('data-id');
      card.style.transform = 'translateX(' + flyX + 'px) rotate(' + (flyX / 18) + 'deg)';
      card.style.opacity = '0';
      fetch('/m/triage/' + id, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: 'action=' + action
      }).catch(function () {});
      setTimeout(function () {
        card.remove();
        var next = topCard();
        if (next) bind(next);
        else {
          var s = document.getElementById('feed-stack');
          if (s) s.innerHTML = '<div class="m-empty">No more deals in your feed.<br>Great hunting today.</div>';
        }
      }, 300);
    }

    // expose button-driven actions
    window.swipeAction = function (action) {
      var c = topCard();
      if (c) commit(c, action, action === 'like' ? 600 : -600);
    };

    bind(topCard());
  }

  document.addEventListener('DOMContentLoaded', initSwipe);
  if (document.readyState !== 'loading') initSwipe();
})();
