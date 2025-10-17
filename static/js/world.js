let worldMap;

function initWorldMap() {
  worldMap = new google.maps.Map(document.getElementById("map"), {
    center: { lat: 30, lng: 15 },
    zoom: 3,
    minZoom: 2,
    maxZoom: 6,
    restriction: {
      latLngBounds: { north: 85, south: -60, west: -30, east: 150 },
      strictBounds: true
    },
    mapTypeId: google.maps.MapTypeId.HYBRID,
    streetViewControl: false,
    mapTypeControl: false,
    fullscreenControl: true,
    styles: [
      { featureType: "poi", stylers: [{ visibility: "off" }] },
      { featureType: "transit", stylers: [{ visibility: "off" }] },
      { featureType: "road", stylers: [{ visibility: "off" }] },
      { featureType: "administrative", elementType: "labels.icon", stylers: [{ visibility: "off" }] }
    ]
  });

  const countries = window.__COUNTRIES__ || {};

  // slugs attendus sur la page monde
  const TARGETS = {
    serbia:     { iso2: "RS", iso3: "SRB", name: "Serbia" },
    poland:     { iso2: "PL", iso3: "POL", name: "Poland" },
    luxembourg: { iso2: "LU", iso3: "LUX", name: "Luxembourg" },
    france:     { iso2: "FR", iso3: "FRA", name: "France" }
  };

  const labelMarkers = [];

  fetch("/static/geojson/custom.geo.json")
    .then(r => r.json())
    .then(geo => {
      // Ajoute uniquement les features qui matchent nos cibles
      geo.features.forEach(f => {
        const props = f.properties || {};
        const slug =
          mapSlugByISO(props, TARGETS) ||
          mapSlugByName(props, TARGETS);

        if (!slug) return; // on ignore les autres pays

        f.properties = { ...props, countrySlug: slug };

        worldMap.data.addGeoJson({ type: "FeatureCollection", features: [f] });

        // Label discret centré
        const center = getFeatureCenterFromGeo(f);
        const labelText = countries[slug]?.name || getCountryPropName(props) || slug;
        const marker = new google.maps.Marker({
          position: center,
          map: worldMap,
          icon: { path: google.maps.SymbolPath.CIRCLE, scale: 0 },
          label: { text: labelText, className: "gmap-country-label" }
        });
        labelMarkers.push(marker);
      });

      // Style par défaut + hover via un attribut custom
      worldMap.data.setStyle(feature => {
        const hovered = feature.getProperty("__hover") === true;
        return {
          visible: !!feature.getProperty("countrySlug"),
          fillColor: "#39ff14",
          fillOpacity: hovered ? 0.35 : 0.2,
          strokeColor: "#39ff14",
          strokeWeight: hovered ? 2.4 : 2,
          zIndex: hovered ? 2 : 1
        };
      });

      worldMap.data.addListener("mouseover", e => {
        if (!e.feature.getProperty("countrySlug")) return;
        e.feature.setProperty("__hover", true);
        worldMap.getDiv().style.cursor = "pointer";
      });

      worldMap.data.addListener("mouseout", e => {
        if (!e.feature.getProperty("countrySlug")) return;
        e.feature.setProperty("__hover", false);
        worldMap.getDiv().style.cursor = "default";
      });

      worldMap.data.addListener("click", e => {
        const slug = e.feature.getProperty("countrySlug");
        const url = countries[slug]?.url;
        if (url) window.location.href = url;
      });
    })
    .catch(err => console.error("GeoJSON load error:", err));
}

/* -------- Helpers -------- */

function getCountryPropName(props = {}) {
  return (
    props.name ||
    props.NAME ||
    props.name_long ||
    props.admin ||
    props.ADMIN ||
    props.geounit ||
    props.sovereignt ||
    ""
  );
}

// Match ISO avec variantes possibles de clés
function mapSlugByISO(props, targets) {
  const iso2 = String(
    props.iso_a2 || props.ISO_A2 || props.wb_a2 || props.WB_A2 || ""
  ).toUpperCase();

  const iso3 = String(
    props.adm0_a3 || props.ADM0_A3 || props.iso_a3 || props.ISO_A3 || props.un_a3 || props.UN_A3 || ""
  ).toUpperCase();

  for (const [slug, spec] of Object.entries(targets)) {
    if ((spec.iso2 && iso2 === spec.iso2) || (spec.iso3 && iso3 === spec.iso3)) {
      return slug;
    }
  }
  return null;
}

// Fallback sur le nom
function mapSlugByName(props, targets) {
  const n = String(getCountryPropName(props)).trim();
  for (const [slug, spec] of Object.entries(targets)) {
    if (n === spec.name) return slug;
    if (slug === "france" && /france|french republic|metropolitan france/i.test(n)) return "france";
  }
  return null;
}

// Centre approx à partir d’un GeoJSON Feature (Polygon/MultiPolygon)
function getFeatureCenterFromGeo(featureGeo) {
  const b = new google.maps.LatLngBounds();
  const g = new google.maps.Data.Feature(featureGeo).getGeometry();
  g.forEachLatLng(ll => b.extend(ll));
  return b.isEmpty() ? worldMap.getCenter() : b.getCenter();
}

window.initWorldMap = initWorldMap;
