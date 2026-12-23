/* Admin, Proches et voix : copier un lien, et confirmer ce qui ne se rattrape pas. */
document.querySelectorAll('[data-copier]').forEach(function (bouton) {
    bouton.addEventListener('click', function () {
        var champ = bouton.parentNode.querySelector('input');
        champ.select();
        navigator.clipboard.writeText(champ.value).then(function () {
            bouton.textContent = 'Copié';
            setTimeout(function () { bouton.textContent = 'Copier'; }, 1500);
        });
    });
});
document.querySelectorAll('form[data-confirmer]').forEach(function (form) {
    form.addEventListener('submit', function (ev) {
        if (!confirm(form.getAttribute('data-confirmer'))) ev.preventDefault();
    });
});
