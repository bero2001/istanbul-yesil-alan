const istanbulBounds = [[27.0, 40.7], [30.7, 41.5]];

const map = new maplibregl.Map({
  container: 'map',
  style: 'https://api.maptiler.com/maps/basic/style.json?key=7HURHNYJKglNoxfFEHYp',
  center: [28.80303, 41.16259],
  minZoom: 9,
  maxZoom: 17,
  maxBounds: istanbulBounds
});

let isSimulationMode = false;
let aktifPopup = null;

// ---- kirletici konfigürasyonu (WHO 2021 yıllık referanslı eşikler) ----
const KIRLETICI = {
  pm10: { ad: 'PM10', stops: [20, '#2ecc71', 30, '#f1c40f', 45, '#e67e22', 70, '#e74c3c'] },
  no2:  { ad: 'NO2',  stops: [10, '#2ecc71', 20, '#f1c40f', 30, '#e67e22', 40, '#e74c3c'] }
};
let aktifKirletici = 'pm10';

// simülasyon durumu (kirletici seçici değişince yeniden renklendirmek için)
let sonTahmin = null;     // {pm10, no2}
let simBadgeEl = null;
let simIlceAd = null;

function renkHesapla(value, kod) {
  const s = KIRLETICI[kod].stops;
  let renk = s[1];
  for (let i = 0; i < s.length; i += 2) {
    if (value >= s[i]) renk = s[i + 1];
  }
  return renk;
}

function legendGuncelle() {
  const sim = isSimulationMode;
  document.getElementById('legend-green').style.display = sim ? 'none' : 'block';
  document.getElementById('legend-pm10').style.display = (sim && aktifKirletici === 'pm10') ? 'block' : 'none';
  document.getElementById('legend-no2').style.display  = (sim && aktifKirletici === 'no2')  ? 'block' : 'none';
}

// badge'i iki değerle doldur + aktif kirleticiye göre ilçeyi boya
function uygulaTahmin() {
  if (!simBadgeEl || !sonTahmin) return;
  const v = sonTahmin[aktifKirletici];
  const renk = renkHesapla(v, aktifKirletici);
  simBadgeEl.innerHTML = `
    <div class="badge-line ${aktifKirletici === 'pm10' ? 'aktif' : ''}">PM10: ${sonTahmin.pm10.toFixed(1)} µg/m³</div>
    <div class="badge-line ${aktifKirletici === 'no2'  ? 'aktif' : ''}">NO2: ${sonTahmin.no2.toFixed(1)} µg/m³</div>
  `;
  simBadgeEl.style.backgroundColor = renk;
  if (simIlceAd) {
    map.setPaintProperty('ilce-fill', 'fill-color',
      ['match', ['get', 'ilceAd'], simIlceAd, renk, '#e0e0e0']);
  }
}

document.getElementById('closeChartBtn').addEventListener('click', () => {
  document.getElementById('barChartContainer').style.display = 'none';
});

// ---- kirletici seçici ----
document.querySelectorAll('input[name="kirletici"]').forEach(r => {
  r.addEventListener('change', (e) => {
    aktifKirletici = e.target.value;
    legendGuncelle();
    uygulaTahmin();   // sim açıksa ilçeyi yeni kirleticiye göre yeniden boya
  });
});

document.getElementById('simToggle').addEventListener('change', (e) => {
  isSimulationMode = e.target.checked;
  document.getElementById('mode-text').innerText = isSimulationMode ? "AI Simulation" : "Current State";

  if (aktifPopup) { aktifPopup.remove(); aktifPopup = null; }
  sonTahmin = null; simBadgeEl = null; simIlceAd = null;

  if (isSimulationMode) {
    map.easeTo({ pitch: 55, duration: 1500 });
    document.getElementById("barChartContainer").style.display = "none";
    document.getElementById("kirletici-panel").style.display = "flex";
    legendGuncelle();
    map.setPaintProperty('ilce-fill', 'fill-color', '#e0e0e0');
  } else {
    map.easeTo({ pitch: 0, duration: 1500 });
    document.getElementById("kirletici-panel").style.display = "none";
    legendGuncelle();
    map.setPaintProperty('ilce-fill', 'fill-color', [
      'interpolate', ['linear'], ['get', 'kisi_basi_m2'],
      0, '#cccccc', 2, '#ffff00', 5, '#90ee90', 10, '#006400'
    ]);
  }
});

map.on('load', async () => {
  map.addLayer({
    'id': '3d-buildings',
    'source': 'maptiler_planet',
    'source-layer': 'building',
    'filter': ['all', ['==', 'render_height', 'true'], ['has', 'render_height']],
    'type': 'fill-extrusion',
    'minzoom': 14,
    'paint': {
      'fill-extrusion-color': '#e0e0e0',
      'fill-extrusion-height': ['get', 'render_height'],
      'fill-extrusion-base': ['get', 'render_min_height'],
      'fill-extrusion-opacity': 0.7
    }
  });

  const ilceData = await fetch('ilce_geojson.json').then(r => r.json());
  const yesilData = await fetch('yesil_alanlar.geojson').then(r => r.json());

  ilceData.features.forEach(f => {
    f.properties.ilceAd = f.properties.address?.town || f.properties.Town || 'Unknown';
    f.properties.kisi_basi_m2 = 0;
    f.properties.yesilalan_m2 = 0;
  });

  map.addSource('ilceler', { type: 'geojson', data: ilceData });

  map.addLayer({
    id: 'ilce-fill',
    type: 'fill',
    source: 'ilceler',
    paint: {
      'fill-color': [
        'interpolate', ['linear'], ['get', 'kisi_basi_m2'],
        0, '#cccccc', 2, '#ffff00', 5, '#90ee90', 10, '#006400'
      ],
      'fill-opacity': 0.6
    }
  });

  map.addLayer({
    id: 'ilce-outline',
    type: 'line',
    source: 'ilceler',
    paint: { 'line-color': '#333', 'line-width': 1.5 }
  });

  map.on('click', 'ilce-fill', async (e) => {
    const clickedIlceAd = e.features[0].properties.ilceAd;
    const fullIlce = ilceData.features.find(f => f.properties.ilceAd === clickedIlceAd);

    document.getElementById('loading').style.display = 'block';

    let toplamYesilAlan = 0, kisiBasi = 0;
    let olculenPm10 = null, olculenNo2 = null;
    let parcaliYesilAlanlar = [];

    try {
      const res = await fetch(`http://127.0.0.1:8000/ilceler/${encodeURIComponent(clickedIlceAd)}`);
      const data = await res.json();
      toplamYesilAlan = data.yesil_alan_m2;
      kisiBasi = data.kisi_basi_m2;
      olculenPm10 = data.pm10_yillik;
      olculenNo2 = data.no2_yillik;

      const yesilRes = await fetch(`http://127.0.0.1:8000/yesil_alanlar/${encodeURIComponent(clickedIlceAd)}`);
      const yesilJson = await yesilRes.json();

      // --- TURF: park parçalarını ilçeyle kes (DOKUNULMADI) ---
      parcaliYesilAlanlar = yesilData.features
        .map(p => turf.intersect(p, fullIlce))
        .filter(Boolean);

    } catch (err) {
      alert("API Connection Error");
    } finally {
      document.getElementById('loading').style.display = 'none';
    }

    ilceData.features.forEach(f => {
      f.properties.kisi_basi_m2 = 0;
      f.properties.yesilalan_m2 = 0;
    });
    fullIlce.properties.kisi_basi_m2 = kisiBasi;
    fullIlce.properties.yesilalan_m2 = toplamYesilAlan;
    map.getSource('ilceler').setData(ilceData);

    if (map.getSource('yesil-alanlar')) {
      if (map.getLayer('yesil-alan-fill')) map.removeLayer('yesil-alan-fill');
      if (map.getLayer('yesil-alan-outline')) map.removeLayer('yesil-alan-outline');
      map.removeSource('yesil-alanlar');
    }

    map.addSource('yesil-alanlar', {
      type: 'geojson',
      data: { type: 'FeatureCollection', features: parcaliYesilAlanlar }
    });

    map.addLayer({
      id: 'yesil-alan-fill',
      type: 'fill',
      source: 'yesil-alanlar',
      paint: { 'fill-color': '#2ecc71', 'fill-opacity': 0 }
    });

    map.addLayer({
      id: 'yesil-alan-outline',
      type: 'line',
      source: 'yesil-alanlar',
      paint: { 'line-color': '#27ae60', 'line-width': 1 }
    });

    let opacity = 0;
    const interval = setInterval(() => {
      opacity += 0.05;
      if (opacity >= 0.4) {
        map.setPaintProperty('yesil-alan-fill', 'fill-opacity', 0.4);
        clearInterval(interval);
      } else {
        map.setPaintProperty('yesil-alan-fill', 'fill-opacity', opacity);
      }
    }, 30);

    const gercekNufus = kisiBasi > 0 ? Math.round(toplamYesilAlan / kisiBasi) : 150000;
    let popupContent = "";

    if (!isSimulationMode) {
      const pm10Txt = (olculenPm10 != null) ? olculenPm10.toFixed(1) : '–';
      const no2Txt  = (olculenNo2  != null) ? olculenNo2.toFixed(1)  : '–';
      popupContent = `<strong>${clickedIlceAd}</strong><br>
        Total Green Area: ${toplamYesilAlan.toFixed(2)} m²<br>
        Green Area Per Capita: ${kisiBasi.toFixed(2)} m²<br>
        <span style="color:#666">Measured PM10: ${pm10Txt} µg/m³ · NO2: ${no2Txt} µg/m³</span>`;
      document.getElementById("barChartContainer").style.display = "block";

      const ctx = document.getElementById('barChart').getContext('2d');
      if (window.barChartInstance) window.barChartInstance.destroy();
      window.barChartInstance = new Chart(ctx, {
        type: 'bar',
        data: {
          labels: ['Total Area', 'Per Capita Area'],
          datasets: [
            { label: 'Total Green Area', data: [toplamYesilAlan, null], backgroundColor: '#2ecc71', yAxisID: 'y1' },
            { label: 'Per Capita Area', data: [null, kisiBasi], backgroundColor: '#3498db', yAxisID: 'y2' }
          ]
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { title: { display: true, text: clickedIlceAd, font: { size: 16 } }, legend: { display: false } },
          scales: {
            y1: { beginAtZero: true, position: 'left', title: { display: true, text: 'Total Green Area (m²)', font: { size: 10 } } },
            y2: { beginAtZero: true, position: 'right', grid: { drawOnChartArea: false }, title: { display: true, text: 'Per Capita Area (m²)', font: { size: 10 } } }
          }
        }
      });
    } else {
      document.getElementById("barChartContainer").style.display = "none";
      popupContent = `
        <div class="sim-popup">
            <h3>${clickedIlceAd} - Simulation</h3>
            <div class="sim-slider-container">
                <label>Population: <span id="nufus-val">${gercekNufus.toLocaleString('en-US')}</span></label>
                <input type="range" id="nufus-slider" min="10000" max="1000000" step="1000" value="${gercekNufus}">
            </div>
            <div class="sim-slider-container">
                <label>Green Area (Per Capita): <span id="yesil-val">${kisiBasi.toFixed(2)}</span> m²</label>
                <input type="range" id="yesil-slider" min="0" max="35" step="0.01" value="${kisiBasi.toFixed(2)}">
            </div>
            <div id="aq-badge" class="pm25-badge">Calculating...</div>
        </div>
      `;
    }

    if (aktifPopup) aktifPopup.remove();

    aktifPopup = new maplibregl.Popup()
      .setLngLat(e.lngLat)
      .setHTML(popupContent)
      .addTo(map);

    aktifPopup.on('close', () => {
      sonTahmin = null; simBadgeEl = null; simIlceAd = null;
      if (isSimulationMode) {
        map.setPaintProperty('ilce-fill', 'fill-color', '#e0e0e0');
      }
    });

    if (isSimulationMode) {
      const nufusSlider = document.getElementById('nufus-slider');
      const yesilSlider = document.getElementById('yesil-slider');
      const nufusVal = document.getElementById('nufus-val');
      const yesilVal = document.getElementById('yesil-val');
      simBadgeEl = document.getElementById('aq-badge');
      simIlceAd = clickedIlceAd;

      const simuleEt = async () => {
        const currentNufus = nufusSlider.value;
        const currentYesil = yesilSlider.value;

        nufusVal.innerText = parseInt(currentNufus).toLocaleString('en-US');
        yesilVal.innerText = currentYesil;

        try {
          const response = await fetch('http://127.0.0.1:8000/api/tahmin-et', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'accept': 'application/json' },
            body: JSON.stringify({ nufus: parseInt(currentNufus), kisi_basi_m2: parseFloat(currentYesil) })
          });
          const result = await response.json();
          sonTahmin = result.tahmin;   // {pm10, no2}
          uygulaTahmin();
        } catch (err) {
          simBadgeEl.innerText = "Connection Error";
          simBadgeEl.style.backgroundColor = "#7f8c8d";
        }
      };

      nufusSlider.addEventListener('input', simuleEt);
      yesilSlider.addEventListener('input', simuleEt);
      simuleEt();
    }
  });
});