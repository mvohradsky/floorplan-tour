(async function(){
  // Načti floorplan a seznam scén
  const fpRes = await fetch("/floorplan.json");
  const floorplan = await fpRes.json();

  const scenes = floorplan.cameras.map(c => ({
    name: c.name,
    url: `../scenes/${c.name}`
  }));

  // Vytvoř Marzipano viewer
  const viewerElem = document.getElementById("viewer");
  const viewer = new Marzipano.Viewer(viewerElem);
  const limiter = Marzipano.RectilinearView.limit.traditional(1024, 100*Math.PI/180);
  const view = new Marzipano.RectilinearView({ yaw: 0, pitch: 0, fov: Math.PI/2 }, limiter);

  let sceneMap = {};
  function createScene(sceneDef){
    const source = Marzipano.ImageUrlSource.fromString(sceneDef.url);
    const geometry = new Marzipano.EquirectGeometry([{ width: 4000 }]); // uprav dle rozlišení
    const scene = viewer.createScene({ source, geometry, view, pinFirstLevel: true });
    return scene;
  }

  scenes.forEach(sdef => {
    const s = createScene(sdef);
    sceneMap[sdef.name] = s;
  });

  // seznam scén
  const list = document.getElementById("sceneList");
  scenes.forEach(s => {
    const li = document.createElement("li");
    li.textContent = s.name;
    li.onclick = () => sceneMap[s.name].switchTo();
    list.appendChild(li);
  });

  // Vykresli floorplan (SVG do DIVu)
  const fpDiv = document.getElementById("floorplan");
  const W=300, H=200;
  fpDiv.innerHTML = `<svg id="fpsvg" width="${W}" height="${H}" viewBox="0 0 1600 1000"></svg>`;
  const svg = fpDiv.querySelector("#fpsvg");

  // pokoje (polygony)
  (floorplan.rooms || []).forEach(r => {
    const points = r.polygon.map(([x,y]) => `${x + r.offset[0]},${y + r.offset[1]}`).join(" ");
    const poly = document.createElementNS("http://www.w3.org/2000/svg","polygon");
    poly.setAttribute("points", points);
    poly.setAttribute("fill","none");
    poly.setAttribute("stroke","#333");
    poly.setAttribute("stroke-width","3");
    svg.appendChild(poly);
  });

  // kamery (hotspoty) – klik přepne scénu
  floorplan.cameras.forEach(c => {
    const g = document.createElementNS("http://www.w3.org/2000/svg","g");
    const circ = document.createElementNS("http://www.w3.org/2000/svg","circle");
    circ.setAttribute("cx", c.x); circ.setAttribute("cy", c.y);
    circ.setAttribute("r","10"); circ.setAttribute("fill","red");
    g.appendChild(circ);

    g.addEventListener("click", () => sceneMap[c.name].switchTo());
    svg.appendChild(g);
  });

  // start – první scéna
  if (scenes.length) sceneMap[scenes[0].name].switchTo();
})();
