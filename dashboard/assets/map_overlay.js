// Keeps the map's selection overlay (plant-map-overlay) at the same zoom and pan as
// the base map (plant-map). See dashboard/views/plant_map.py.
(function () {
    var BASE = "plant-map", OVERLAY = "plant-map-overlay";
    var KEYS = [["projection", "scale"], ["projection", "rotation", "lon"],
                ["projection", "rotation", "lat"], ["center", "lon"], ["center", "lat"]];

    function graph(id) {
        var el = document.getElementById(id);
        return el && el.querySelector(".js-plotly-plot");
    }

    function view(gd) {
        var geo = gd && gd._fullLayout && gd._fullLayout.geo;
        if (!geo) return null;
        var out = {};
        KEYS.forEach(function (path) {
            var v = geo;
            path.forEach(function (k) { v = v == null ? v : v[k]; });
            out["geo." + path.join(".")] = v;
        });
        return out;
    }

    function sync() {
        var base = graph(BASE), overlay = graph(OVERLAY);
        var vb = view(base), vo = view(overlay);
        if (!vb || !vo || !window.Plotly) return;
        var differs = Object.keys(vb).some(function (k) {
            return typeof vb[k] === "number" && Math.abs(vb[k] - vo[k]) > 1e-9;
        });
        if (differs) window.Plotly.relayout(overlay, vb);
    }

    function attach() {
        var base = graph(BASE), overlay = graph(OVERLAY);
        if (base && base.on && !base._overlaySync) {
            base.on("plotly_relayout", sync);
            base.on("plotly_afterplot", sync);
            base._overlaySync = true;
        }
        if (overlay && overlay.on && !overlay._overlaySync) {
            overlay.on("plotly_afterplot", sync);
            overlay._overlaySync = true;
        }
    }

    setInterval(attach, 500);
})();
