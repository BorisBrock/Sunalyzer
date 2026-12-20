// Run with node --test tests/ult.test.cjs
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const context = {};
const site = path.join(__dirname, "../site");
vm.runInNewContext(fs.readFileSync(path.join(site, "js/ult.js"), "utf8"), context);
const {morning, lightTime} = context;

test("Paris in June and December, geometric horizon", () => {
    for (const [month, hour] of [[5, 3.9], [11, 7.8]]) {
        const day = Date.UTC(2025, month, 21);
        const rise = morning(day, 48.8566, 2.3522);
        assert.ok(Math.abs((rise - day) / 3600000 - hour) < 0.16);
        assert.equal(lightTime(rise, 48.8566, 2.3522), "07:00:00");
        assert.equal(lightTime(rise - 1, 48.8566, 2.3522), "06:59:59");
    }
});

test("no civil clock jump at either French DST transition", () => {
    for (const t of [Date.UTC(2025, 2, 30, 1), Date.UTC(2025, 9, 26, 1)]) {
        const seconds = now => lightTime(now, 49, 2).split(":").reduce((a, b) => a * 60 + Number(b), 0);
        assert.ok(Math.abs(seconds(t) - seconds(t - 60000) - 60) <= 1);
    }
});

test("date line, leap day and new year", () => {
    for (const longitude of [-179, 179]) {
        for (const day of [Date.UTC(2024, 1, 29), Date.UTC(2025, 0, 1)]) {
            assert.equal(lightTime(morning(day, -34, longitude), -34, longitude), "07:00:00");
        }
    }
});

test("polar day, polar night and invalid input", () => {
    for (const month of [5, 11]) assert.equal(lightTime(Date.UTC(2025, month, 21), 80, 0), null);
    assert.equal(lightTime(Date.now(), 0, 181), null);
    assert.equal(lightTime(Date.now(), NaN, 0), null);
});

test("page restores the reference point and updates the bookmark", () => {
    const html = fs.readFileSync(path.join(site, "ult.html"), "utf8");
    const elements = {};
    for (const [, id] of html.matchAll(/ id="(\w+)"/g)) {
        elements[id] = {get valueAsNumber() { return Number(this.value); }};
    }
    let submit, bookmark;
    elements.location.addEventListener = (name, fn) => { submit = fn; };
    Object.assign(context, {
        document: {getElementById: id => elements[id]},
        window: {location: {hash: "#lat=40&lon=-70"}},
        history: {replaceState: (a, b, url) => { bookmark = url; }},
        URLSearchParams, setInterval() {}
    });
    vm.runInNewContext(html.split("<script>")[1].split("</script>")[0], context);
    assert.equal(elements.status.textContent, "ULT at 40°, -70°");
    elements.lat.value = "45";
    submit({preventDefault() {}});
    assert.equal(bookmark, "#lat=45&lon=-70");
    assert.match(elements.clock.textContent, /^\d\d:\d\d:\d\d$/);
});
