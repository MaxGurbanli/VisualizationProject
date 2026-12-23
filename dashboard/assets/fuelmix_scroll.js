// Mouse wheel over the fuel-mix bars scrolls along the countries (views/fuel_mix.py).
// Plotly's own wheel action would zoom, i.e. change how many countries are visible.
(function () {
    document.addEventListener("wheel", function (event) {
        var graph = event.target.closest && event.target.closest("#fuel-mix");
        var gd = graph && graph.querySelector(".js-plotly-plot");
        if (!gd || !gd._fullLayout || !gd._fullLayout.yaxis) { return; }
        event.preventDefault();
        var axis = gd._fullLayout.yaxis;                 // reversed: range[0] is the bottom row
        var last = gd.data[0].y.length - 0.5, rows = axis.range[0] - axis.range[1];
        var step = event.deltaY > 0 ? 3 : -3;
        var top = Math.max(-0.5, Math.min(axis.range[1] + step, last - rows));
        if (top !== axis.range[1]) {
            window.Plotly.relayout(gd, {"yaxis.range": [top + rows, top]});
        }
    }, {passive: false});
})();
