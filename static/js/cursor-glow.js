// Эффекти курсор — нур аз паси курсор (бе китобхонаи берунӣ)
(function () {
    'use strict';

    try {
        // Барои саҳифаҳои муҳим (тест) эффекти курсор фаъол нашавад
        var skipPaths = ['/take_test'];
        var currentPath = window.location.pathname;
        for (var i = 0; i < skipPaths.length; i++) {
            if (currentPath.indexOf(skipPaths[i]) !== -1) return;
        }

        // prefers-reduced-motion — бе эффект
        if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

        // Мабодо дар телефони сенсорӣ — бе эффект
        if (window.matchMedia && window.matchMedia('(hover: none)').matches) return;

        var glow = document.createElement('div');
        glow.className = 'cursor-glow';
        document.body.appendChild(glow);

        var targetX = window.innerWidth / 2;
        var targetY = window.innerHeight / 2;
        var currentX = targetX;
        var currentY = targetY;

        document.addEventListener('mousemove', function (e) {
            targetX = e.clientX;
            targetY = e.clientY;
            glow.style.opacity = '1';
        });

        document.addEventListener('mouseleave', function () {
            glow.style.opacity = '0';
        });

        function animate() {
            currentX += (targetX - currentX) * 0.08;
            currentY += (targetY - currentY) * 0.08;
            glow.style.transform = 'translate3d(' + currentX + 'px,' + currentY + 'px,0) translate(-50%, -50%)';
            requestAnimationFrame(animate);
        }

        animate();
    } catch (e) {
        // Агар хато бошад, ба саҳифа таъсир нарасонад
    }
})();
