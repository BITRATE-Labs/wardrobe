// Original line icons and a small fictional collection for the disposable demo.
const paths = {
  mark: "M12 9V8.2a3 3 0 1 0-3-3 M12 9 2 16a1.8 1.8 0 0 0 1 3h18a1.8 1.8 0 0 0 1-3Z M7 16h10",
  menu: "M3 6h18M3 12h18M3 18h18",
  search: "M16.5 16.5 21 21M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0",
  back: "M20 12H4m7-7-7 7 7 7",
  right: "M5 12h14m-6-6 6 6-6 6",
  plus: "M5 12h14M12 5v14",
  close: "M5 5l14 14M5 19 19 5",
  transfer: "M3 7h17m-4-4 4 4-4 4M21 17H4m4 4-4-4 4-4",
  storage: "M4 4h16l2 10v6H2v-6L4 4ZM2 14h20M6 17h2",
  Library: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  Sets: "m12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 16l10 5 10-5",
  Clothing: "m8 3-6 4 2.5 5L7 11v10h10V11l2.5 1L22 7l-6-4a4 4 0 0 1-8 0Z",
  Accessories: "M8 20h8l3-11A7 7 0 0 0 5 9Zm0-10h8M9 6l1-3m5 3-1-3",
  Jewelry: "M2 4q1 11 10 11T22 4M12 15l3 3-3 4-3-4Z",
  Avatars: "M17 8a5 5 0 1 1-10 0 5 5 0 1 1 10 0M3 21c1-8 17-8 18 0",
  Worlds: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2C6 7 6 17 12 22c6-5 6-15 0-20",
  Resources: "M12 2 3 7v10l9 5 9-5V7ZM3 7l9 5 9-5m-9 5v10M8 4l9 5",
  Tools: "M14 3a6 6 0 0 0-5 8l-6 6a3 3 0 0 0 4 4l6-6a6 6 0 0 0 8-7l-4 4-5-5 4-4Z",
  edit: "M4 16 17 3l4 4L8 20l-5 1Zm10-10 4 4",
  history: "M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l4 2",
  tag: "M3 3h9l10 10-9 9L3 12Zm4 4h.5v.5H7Z",
  fit: "m5 12 4 4L19 6",
  file: "M3 6h7l2 2h9v12H3ZM3 11h18",
  receipt: "M5 2 8 4l4-2 4 2 3-2v20l-3-2-4 2-4-2-3 2ZM9 9h6M9 13h5",
  copy: "M8 8h12v13H8zM4 16H3V3h12v1",
  photo: "M3 4h18v16H3ZM3 16l5-4 4 3 5-6 4 5M10 9a1 1 0 1 1-2 0 1 1 0 1 1 2 0",
  external: "M13 3h8v8m0-8L10 14m0-9H4v15h15v-6",
  upload: "M12 16V3m-6 6 6-6 6 6M3 15v6h18v-6",
  download: "M12 3v13m-6-6 6 6 6-6M3 15v6h18v-6",
  trash: "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15m-8 5v6m4-6v6",
  Bottoms: "M6 3h12l2 17h-6l-2-10-2 10H4ZM6 6h12",
  Feet: "M4 4h6q1 9 9 10 3 1 2 6H3ZM3 17h18M8 10l5-1m-3 4 5-1",
  Dresses: "M8 3q4 6 8 0l1 6-2 2 5 9H4l5-9-2-2ZM9 11h6",
  Hats: "M4 14C2 1 21 1 20 14M4 14h16l2 3c-4 3-16 3-20 0ZM12 5v9",
  Glasses: "M2 8h8v4a4 4 0 0 1-8 0Zm12 0h8v4a4 4 0 0 1-8 0Zm-4 2h4",
  Hair: "M4 19C3-3 21-1 20 12l-1 9-3-7m-9 6 1-7q4-1 6-7 0 6 5 7",
  Lighting: "M9 18h6m-5 3h4M9 15C0 5 9 2 12 2s12 3 3 13Z",
  Furniture: "M5 13V5q7-4 14 0v8M3 10h3v4h12v-4h3v8H3Zm3 8v3m12-3v3",
  Nature: "M4 17C2 6 15 7 20 2c2 10-1 20-15 17m-2 3 12-12",
  Effects: "m11 3 2 7 7 2-7 2-2 7-2-7-7-2 7-2Zm8 0v4m-2-2h4",
  Materials: "M3 12a9 9 0 1 1 9 9 9 9 0 0 1-9-9M7 12a5 5 0 0 1 5-5M9 20q2-8 12-9"
};
const aliases = {
  Layers: "Clothing", Tops: "Clothing", Suits: "Clothing", Underlayers: "Clothing", Footwear: "Feet",
  Bodies: "Avatars", Heads: "Avatars", Appearance: "Avatars", Props: "Resources", Packages: "Resources",
  "Ears & tails": "Hair", "Avatar systems": "Tools", Animations: "Avatars", "Flow toys": "Effects",
  "World props": "Resources", "World systems": "Worlds", Environments: "Worlds", Architecture: "Worlds",
  "Stage & DJ": "Lighting", "Video & audio": "photo", Games: "Library", Icons: "Library", Shaders: "Materials",
  Textures: "photo"
};

function svg(tag, attrs) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, value] of Object.entries(attrs)) el.setAttribute(k, value);
  return el;
}

export function icon(name) {
  const el = svg("svg", { viewBox: "0 0 24 24", "aria-hidden": true, class: "icon", fill: "none",
    stroke: "currentColor", "stroke-width": 1.7, "stroke-linejoin": "round", "stroke-linecap": "round" });
  el.append(svg("path", { d: paths[aliases[name] || name] || paths.Resources }));
  return el;
}

const ink = "#24232d", cream = "#ffefd7", mint = "#c8f58d", lilac = "#ad9ceb", orange = "#ff815a";
const artboard = {
  pilot: ["#4a4360", [orange, "M66 31Q90 22 114 31L124 47 150 54 170 126 150 133 131 91 133 145Q90 152 47 145L49 91 30 133 10 126 30 54 56 47Z"],
    [cream, "M30 54 54 48 72 73 49 80 23 81ZM150 54 126 48 108 73 131 80 157 81Z"],
    [ink, "M61 36 89 58 72 77 53 47ZM119 36 91 58 108 77 127 47ZM87 57h6v89h-6ZM48 139h84v11H48ZM9 126l21 7-3 9-21-7ZM171 126l-21 7 3 9 21-7Z"],
    [cream, "M59 102 76 98 78 119 61 123ZM121 102 104 98 102 119 119 123Z"],
    [mint, "M107 80h15v9h-15Z"], ["none", "M49 82v18m82-18v18M36 70l-8 26M144 70l8 26M67 35q23 13 46 0"]],
  stride: ["#354d4b", [lilac, "M21 59q14-10 29 12l24-23 29 27 32 15q21 3 25 23l-4 14H22L14 99Z"],
    [cream, "M15 105q82 16 143 3l4 15-8 10H21l-8-13ZM24 75l22 18 19-13 26 9-43 18-26-17ZM96 96l14-17 29 13-14 10Z"],
    [mint, "M57 64 75 45l15 10-9 21Z"], ["none", "M92 63 78 75m24-4L88 83m25-7-12 12M28 122h17m91-2h14"]],
  mono: ["#554238", [cream, "M28 107C1-4 177-4 152 107l-12-7C152 7 28 7 40 100Z"],
    [ink, "M30 80q25-15 30 4l12 47q3 16-20 20ZM150 80q-25-15-30 4l-12 47q-3 16 20 20Z"],
    [mint, "M18 91 39 83 55 144Q24 157 18 91ZM162 91 141 83 125 144Q156 157 162 91Z"],
    [orange,"M49 44Q88 9 131 44L137 35Q90-5 43 35Z"], ["none","M27 102l6 19m120-19-6 19"]],
  arc: ["#3b4356", [lilac, "M50 36q40 5 80 0l2 27 28 72q-69 25-140 0l28-72Z"],
    [cream, "M49 38h82v19H49ZM24 122q66 20 132 0l3 10q-69 23-138 0Z"],
    ["none", "M48 61h84M61 65l-19 74m35-74-9 80m36-80 9 80m6-80 19 73M90 62v86"],
    [orange,"M76 37h28v18H76ZM119 77l15-3 5 18-15 3Z"]],
  needle: ["#574450", [mint,"M28 106q0-90 83-72 32 11 28 70L100 117Z"],
    [cream,"M28 106q55 2 111-5 46 14 20 30-60 19-131-25Z"],
    [orange,"M70 73q8-26 27-7t-6 23q-17 3-21-16ZM84 34q6-16 14 0Z"],
    ["none","M87 35Q49 42 48 106M99 35q19 20 18 67M53 117q44 10 102-2"]],
  lens: ["#41495e", [orange,"M12 60h66v27q-2 35-37 29-29-1-29-56Zm156 0h-66v27q2 35 37 29 29-1 29-56Z"],
    [cream,"M18 56h56v8H18Zm88 0h56v8h-56ZM78 72q12-6 24 0v7q-12-5-24 0Z"],
    ["none","m30 92 16-17m-2 23 19-22m56 16 16-17m-2 23 19-22"]],
  one: ["#504635",[cream,"M68 26h44v19l22 12 5 31-10 12-5 44q-34 9-68 0l-5-44-10-12 5-31 22-12Z"],
    [orange,"M68 26h44v20H68ZM55 132h70v13H55Z"],["none","M53 89q36 12 74 0M68 58l5 64m38-64-5 64M90 57v65"]],
  loop: ["#3e514a",[mint,"M49 34a14 14 0 1 1-1 0Zm82 0a14 14 0 1 1-1 0Z"],
    [cream,"M50 59 80 103 50 150 20 103ZM130 59l30 44-30 47-30-47Z"],
    [lilac,"M50 80 65 103 50 128 35 103ZM130 80l15 23-15 25-15-25Z"]],
  leaf: ["#405349", [mint, "M89 111Q12 110 21 37q63 5 68 74ZM93 107Q81 31 152 27q9 63-59 80Z"],
    ["none","M51 68q33 17 39 49m40-60L94 99"],[orange,"M47 103h86l-12 55H59Z"],[cream,"M43 96h94v14H43Z"]],
  light: ["#543c42",[cream,"M35 142h72v10H35ZM53 142 24 78l71-49 5 9-60 46 25 58Z"],
    [mint,"M85 25q28-26 56 18l21 26-66 35-8-32Z"],[orange,"M110 97q19 31 40-21ZM25 80a9 9 0 1 0 17 0 9 9 0 1 0-17 0Z"]],
  foam: ["#44415b",[lilac,"M23 57 90 19l67 38v66l-67 38-67-38Z"],[cream,"M23 57 90 19l67 38-67 37Z"],
    ["none","M90 94v67M44 45l66 36v66M67 32l66 36v69M23 77l67 38M23 99l67 38"]],
  ink: ["#3a5153",[cream,"M90 21a69 69 0 1 1-1 0Z"],[lilac,"M155 69q-26 67-123 49a66 66 0 0 0 123-49Z"],
    [orange,"M70 31l6 20 21 7-21 6-6 20-6-20-20-6 20-7Z"]],
  wave: ["#423951",[lilac,"M39 151C7 36 63 10 105 26q58 10 34 125L110 126 125 79 94 52 57 81Q52 124 69 137Z"],
    [cream,"M89 22c28 27 16 77-52 82Q85 72 52 43ZM112 40q36 20 18 55q-2-34-18-55Z"],
    ["none","M58 45q12 26-19 43M49 108q0 20 9 25M134 104l-7 28"]],
  ear: ["#4a3c46",[orange,"M22 36q52 21 58 96l-58-7ZM158 36q-52 21-58 96l58-7Z"],
    [cream,"M33 63q33 24 30 57l-33-8ZM147 63q-33 24-30 57l33-8Z"],
    [lilac,"m20 114 13 9 6-17 17 18 19-7 4 22H24Zm140 0-13 9-6-17-17 18-19-7-4 22h55Z"]],
  tower: ["#35434e",[ink,"M51 22h78v136H51Z"],[lilac,"M90 36a18 18 0 1 1-1 0ZM90 80a33 33 0 1 1-1 0Z"],
    [cream,"M90 98a15 15 0 1 1-1 0Z"]],
  stage: ["#41495e",[cream,"M12 80h156v24H12ZM22 104h136l-9 36H31Z"],[orange,"M21 54h52v26H21ZM107 54h52v26h-52Z"],
    [ink,"M76 47h28v33H76ZM28 64h36v8H28Zm88 0h36v8h-36Z"],["none","M38 118h103M44 127h90"]]
};

const outfits = {
  look: ["#4a4360", [["pilot", 56, 2, 85], ["arc", 67, 74, 65], ["mono", 9, 53, 57], ["stride", 93, 120, 60]]],
  day: ["#3b504b", [["needle", 24, 15, 75], ["one", 87, 8, 87], ["lens", 15, 63, 67], ["arc", 54, 74, 102]]],
  set: ["#544337", [["tower", 1, 23, 87], ["tower", 94, 23, 87], ["stage", 16, 48, 148]]],
  sound: ["#394960", [["mono", 14, 14, 139], ["loop", 97, 88, 80]]]
};

function drawing(name, x, y, size) {
  const group = svg("g", { transform: "translate(" + x + " " + y + ") scale(" + size / 180 + ")" });
  for (const [fill, d] of artboard[name].slice(1)) group.append(svg("path", { fill, d }));
  return group;
}

export function art(name) {
  const base = outfits[name] || artboard[name];
  const canvas = svg("svg", { viewBox: "0 0 180 180", "aria-hidden": true, stroke: ink,
    "stroke-linejoin": "round", "stroke-linecap": "round", "stroke-width": 2.5 });
  if (!base) return icon("Resources");
  canvas.append(svg("rect", { x: -150, y: -150, width: 480, height: 480, stroke: "none", fill: base[0] }));
  const shapes = outfits[name]?.[1] || [[name, 11, 11, 158]];
  for (const shape of shapes) canvas.append(drawing(...shape));
  return canvas;
}
