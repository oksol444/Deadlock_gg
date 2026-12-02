// Podpowiedzi wymagań hasła na stronie rejestracji. Ostatecznie hasło i tak sprawdza serwer
// (AUTH_PASSWORD_VALIDATORS). Osobny plik zamiast skryptu w HTML - polityka CSP blokuje skrypty inline.
(function () {
    var pw = document.getElementById('id_password1');
    var pw2 = document.getElementById('id_password2');
    var match = document.getElementById('pw-match');
    if (!pw || !pw2 || !match) { return; }
    var tests = {
        length: function (v) { return v.length >= 10; },
        lower: function (v) { return /\p{Ll}/u.test(v); },
        upper: function (v) { return /\p{Lu}/u.test(v); },
        digit: function (v) { return /\p{Nd}/u.test(v); },
        special: function (v) { return /[^\p{L}\p{N}\s]/u.test(v); }
    };
    function update() {
        document.querySelectorAll('#pw-rules li').forEach(function (li) {
            li.classList.toggle('ok', tests[li.dataset.rule](pw.value));
        });
        if (!pw2.value) { match.hidden = true; return; }
        var same = pw.value === pw2.value;
        match.hidden = false;
        match.textContent = same ? 'Hasła są takie same' : 'Hasła się różnią';
        match.className = 'small pw-match ' + (same ? 'ok' : 'bad');
    }
    pw.addEventListener('input', update);
    pw2.addEventListener('input', update);
    update();
})();
