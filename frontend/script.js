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

// YENİ: Grafik Kapatma Butonu İşlevi
document.getElementById('closeChartBtn').addEventListener('click', () => {
    document.getElementById('barChartContainer').style.display = 'none';
});

document.getElementById('simToggle').addEventListener('change', (e) => {
  isSimulationMode = e.target.checked;
  document.getElementById('mode-text').innerText = isSimulationMode ? "AI Simulation" : "Current State";
  
  if (aktifPopup) {
      aktifPopup.remove();
      aktifPopup = null;
  }
  
  if (isSimulationMode) {
    map.easeTo({ pitch: 55, duration: 1500 });
    document.getElementById("barChartContainer").style.display = "none";
    document.getElementById("legend-pm25").style.display = "block";
    document.getElementById("legend-green").style.display = "none";
    
    map.setPaintProperty('ilce-fill', 'fill-color', '#e0e0e0');
  } else {
    map.easeTo({ pitch: 0, duration: 1500 });
    document.getElementById("legend-pm25").style.display = "none"; 
    document.getElementById("legend-green").style.display = "block";
    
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
    let parcaliYesilAlanlar = [];

    try {
      const res = await fetch(`http://127.0.0.1:8000/ilceler/${encodeURIComponent(clickedIlceAd)}`);
      const data = await res.json();
      toplamYesilAlan = data.yesil_alan_m2;
      kisiBasi = data.kisi_basi_m2;

      const yesilRes = await fetch(`http://127.0.0.1:8000/yesil_alanlar/${encodeURIComponent(clickedIlceAd)}`);
      const yesilJson = await yesilRes.json();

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
      popupContent = `<strong>${clickedIlceAd}</strong><br>Total Green Area: ${toplamYesilAlan.toFixed(2)} m²<br>Green Area Per Capita: ${kisiBasi.toFixed(2)} m²`;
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
                <!-- YENİ: step="0.01" yapıldı -->
                <input type="range" id="yesil-slider" min="0" max="35" step="0.01" value="${kisiBasi.toFixed(2)}">
            </div>
            <div id="pm25-badge" class="pm25-badge">Calculating...</div>
        </div>
      `;
    }

    if (aktifPopup) aktifPopup.remove();

    aktifPopup = new maplibregl.Popup()
      .setLngLat(e.lngLat)
      .setHTML(popupContent)
      .addTo(map);

    // YENİ: Popup kapanınca park alanları silinmez, sadece simülasyonlaysan ilçe nötre döner
    aktifPopup.on('close', () => {
        if (isSimulationMode) {
            map.setPaintProperty('ilce-fill', 'fill-color', '#e0e0e0');
        }
    });

    if (isSimulationMode) {
      const nufusSlider = document.getElementById('nufus-slider');
      const yesilSlider = document.getElementById('yesil-slider');
      const nufusVal = document.getElementById('nufus-val');
      const yesilVal = document.getElementById('yesil-val');
      const pm25Badge = document.getElementById('pm25-badge');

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
          const yeniPM25 = result.yeni_pm25_degeri;

          pm25Badge.innerText = `Estimated PM2.5: ${yeniPM25.toFixed(2)}`;

          let dinamikRenk = '#2ecc71'; 
          if(yeniPM25 > 5.0) dinamikRenk = '#f1c40f'; 
          if(yeniPM25 > 8.0) dinamikRenk = '#e67e22'; 
          if(yeniPM25 > 10.0) dinamikRenk = '#e74c3c'; 

          pm25Badge.style.backgroundColor = dinamikRenk;

          map.setPaintProperty('ilce-fill', 'fill-color', [
            'match',
            ['get', 'ilceAd'],
            clickedIlceAd, dinamikRenk,
            '#e0e0e0' 
          ]);

        } catch (err) {
          pm25Badge.innerText = "Connection Error";
          pm25Badge.style.backgroundColor = "#7f8c8d";
        }
      };

      nufusSlider.addEventListener('input', simuleEt);
      yesilSlider.addEventListener('input', simuleEt);
      simuleEt();
    }
  });
});