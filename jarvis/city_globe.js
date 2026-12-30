// Orthographic globe. Land dots were sampled from Natural Earth's 1:110m land polygons.
function createCityGlobe(canvas, places, selectCity) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const radians = Math.PI / 180;
  let latitude = 42, longitude = 70, selected = '';
  let land = [], pins = [], drag;

  function draw() {
    const width = canvas.clientWidth, height = canvas.clientHeight;
    if (!width || !height) return;
    const scale = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    ctx.scale(scale, scale);
    const cx = width / 2, cy = height / 2, radius = Math.min(cx, cy) - 9;
    const north = latitude * radians;
    function project(lat, lon) {
      const phi = lat * radians, delta = (lon - longitude) * radians;
      const parallel = Math.cos(phi) * Math.cos(delta);
      return {
        x: cx + radius * Math.cos(phi) * Math.sin(delta),
        y: cy - radius * (Math.cos(north) * Math.sin(phi) - Math.sin(north) * parallel),
        front: Math.sin(north) * Math.sin(phi) + Math.cos(north) * parallel >= 0
      };
    }
    const ocean = ctx.createRadialGradient(cx - radius / 3, cy - radius / 3, 2, cx, cy, radius);
    ocean.addColorStop(0, '#234250');
    ocean.addColorStop(1, '#101f31');
    ctx.fillStyle = ocean;
    ctx.strokeStyle = '#476677';
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, 2 * Math.PI);
    ctx.fill();
    ctx.stroke();
    ctx.strokeStyle = '#2d495a';
    ctx.lineWidth = .75;
    function line(points) {
      ctx.beginPath();
      let visible = false;
      for (const [lat, lon] of points) {
        const point = project(lat, lon);
        if (point.front && visible) ctx.lineTo(point.x, point.y);
        else if (point.front) ctx.moveTo(point.x, point.y);
        visible = point.front;
      }
      ctx.stroke();
    }
    for (let lat = -60; lat <= 60; lat += 30) {
      line(Array.from({length: 91}, (_, i) => [lat, i * 4]));
    }
    for (let lon = -180; lon < 180; lon += 30) {
      line(Array.from({length: 46}, (_, i) => [i * 4 - 90, lon]));
    }
    ctx.fillStyle = '#78a9ac';
    for (const [lat, lon] of land) {
      const point = project(lat, lon);
      if (point.front) ctx.fillRect(point.x - .8, point.y - .8, 1.6, 1.6);
    }
    pins = [];
    for (const [city, place] of Object.entries(places)) {
      const point = project(...place[5]);
      if (!point.front) continue;
      pins.push({city, ...point});
      ctx.fillStyle = city === selected ? '#ffc675' : '#92ffee';
      ctx.strokeStyle = '#10232a';
      ctx.lineWidth = 1.7;
      ctx.beginPath();
      ctx.arc(point.x, point.y, city === selected ? 5.5 : 4.5, 0, 2 * Math.PI);
      ctx.fill();
      ctx.stroke();
    }
  }
  new ResizeObserver(draw).observe(canvas);
  fetch('land').then(r => r.json()).then(rows => {
    land = Object.entries(rows).flatMap(([lat, longitudes]) => longitudes.map(lon => [Number(lat), lon]));
    draw();
  }).catch(() => draw());
  canvas.onpointerdown = event => {
    if (!event.isPrimary || event.button !== 0) return;
    canvas.setPointerCapture(event.pointerId);
    drag = {x: event.clientX, y: event.clientY, latitude, longitude, moved: false};
  };
  canvas.onpointermove = event => {
    if (!drag || !event.isPrimary) return;
    const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
    if (Math.hypot(dx, dy) > 4) drag.moved = true;
    if (!drag.moved) return;
    longitude = drag.longitude - dx * .55;
    latitude = Math.max(-85, Math.min(85, drag.latitude + dy * .55));
    draw();
  };
  canvas.onpointerup = event => {
    if (!drag || !event.isPrimary) return;
    if (!drag.moved) {
      const rect = canvas.getBoundingClientRect();
      const distance = pin => Math.hypot(event.clientX - rect.left - pin.x, event.clientY - rect.top - pin.y);
      const nearest = pins.filter(pin => distance(pin) < 12).sort((a, b) => distance(a) - distance(b))[0];
      if (nearest) selectCity(nearest.city);
    }
    drag = undefined;
  };
  canvas.onlostpointercapture = () => { drag = undefined; };
  return {
    focus(city) {
      selected = city;
      [latitude, longitude] = places[city][5];
      draw();
    },
    clear(city) {
      if (selected === city) { selected = ''; draw(); }
    }
  };
}
