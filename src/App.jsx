import { useEffect, useState } from "react";
import { ArrowRight, Bookmark, Compass, Download, Heart, MapPin, MessageCircle, Navigation, Search, Send, Share2, Sparkles, ThumbsUp } from "lucide-react";

const API = import.meta.env.VITE_API_URL || "";
const categories = ["All spots", "Nature", "History", "Art & culture", "Local favorites"];

function localKey(placeId) { return `elsewhere-notes-${placeId}`; }
function readLocalNotes(placeId) { return JSON.parse(localStorage.getItem(localKey(placeId)) || "[]"); }
function writeLocalNotes(placeId, notes) { localStorage.setItem(localKey(placeId), JSON.stringify(notes)); }
function safeOsmUrl(value, fallback) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && url.hostname === "www.openstreetmap.org" ? url.toString() : fallback;
  } catch {
    return fallback;
  }
}
function safeWikipediaUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && url.hostname.endsWith(".wikipedia.org") ? url.toString() : "";
  } catch {
    return "";
  }
}
function sharedPlaceFromUrl() {
  const params = new URLSearchParams(window.location.search);
  const id = params.get("place");
  const name = params.get("name");
  const latValue = params.get("lat");
  const lonValue = params.get("lon");
  const lat = Number(latValue);
  const lon = Number(lonValue);
  if (!id || !name || latValue === null || lonValue === null || !Number.isFinite(lat) || !Number.isFinite(lon)) return null;
  const [type, ...osmId] = id.replace(/^osm-/, "").split("-");
  return {
    id, name, category: params.get("category") || "Local spot",
    description: params.get("description") || "",
    address: params.get("address") || "",
    lat, lon, distance_km: Number(params.get("distance")) || 0,
    source: "OpenStreetMap",
    osm_url: safeOsmUrl(params.get("map"), `https://www.openstreetmap.org/${type}/${osmId.join("-")}`),
    wikipedia_url: safeWikipediaUrl(params.get("reference")),
  };
}
function placeShareUrl(place) {
  const url = new URL(window.location.href);
  url.search = new URLSearchParams({
    place: place.id,
    name: place.name,
    category: place.category || "Local spot",
    description: place.description || "",
    address: place.address || "",
    lat: String(place.lat),
    lon: String(place.lon),
    distance: String(place.distance_km || 0),
    map: place.osm_url || "",
    reference: place.wikipedia_url || "",
  }).toString();
  url.hash = "";
  return url.toString();
}
function csvCell(value, untrustedText = false) {
  let text = String(value ?? "");
  if (untrustedText && /^[=+\-@]/.test(text)) text = `'${text}`;
  return `"${text.replace(/"/g, '""')}"`;
}
function actorId() {
  let id = localStorage.getItem("elsewhere-visitor");
  if (!id) { id = crypto.randomUUID(); localStorage.setItem("elsewhere-visitor", id); }
  return id;
}

async function findPlaces(query) {
  try {
    const response = await fetch(`${API}/api/places/search?q=${encodeURIComponent(query)}`);
    if (response.ok) return await response.json();
  } catch { /* use the public OSM endpoints for the static portfolio demo */ }
  const geocodeResponse = await fetch(`https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q=${encodeURIComponent(query)}`);
  if (!geocodeResponse.ok) throw new Error("OpenStreetMap geocoding is temporarily unavailable.");
  const [center] = await geocodeResponse.json();
  if (!center) return { items: [], destination: query };
  const lat = Number(center.lat), lon = Number(center.lon);
  const queryText = `[out:json][timeout:18];(node(around:5000,${lat},${lon})[tourism];way(around:5000,${lat},${lon})[tourism];node(around:5000,${lat},${lon})[historic];way(around:5000,${lat},${lon})[historic];node(around:5000,${lat},${lon})[leisure=park];way(around:5000,${lat},${lon})[leisure=park];node(around:5000,${lat},${lon})[natural~"viewpoint|beach|wood|water"];way(around:5000,${lat},${lon})[natural~"viewpoint|beach|wood|water"];);out center tags 80;`;
  const osmResponse = await fetch("https://overpass-api.de/api/interpreter", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8" }, body: `data=${encodeURIComponent(queryText)}` });
  if (!osmResponse.ok) throw new Error("OpenStreetMap place search is temporarily unavailable.");
  const raw = await osmResponse.json();
  const items = (raw.elements || []).filter(item => item.tags?.name).map(item => {
    const tags = item.tags;
    const coords = item.center || item;
    const category = tags.historic ? "History" : tags.natural || tags.leisure ? "Nature" : tags.tourism === "museum" ? "Art & culture" : "Local spot";
    const id = `osm-${item.type}-${item.id}`;
    return {
      id, name: tags.name, category, description: tags.description || "",
      address: [tags["addr:street"], tags["addr:city"]].filter(Boolean).join(", ") || center.display_name,
      lat: coords.lat, lon: coords.lon,
      distance_km: Math.round(Math.hypot((coords.lat - lat) * 111, (coords.lon - lon) * 80) * 10) / 10,
      source: "OpenStreetMap", osm_url: `https://www.openstreetmap.org/${item.type}/${item.id}`,
      wikipedia_url: tags.wikipedia ? `https://${tags.wikipedia.split(":")[0] || "en"}.wikipedia.org/wiki/${encodeURIComponent(tags.wikipedia.split(":").slice(1).join(":"))}` : "",
      community_count: 0, tags
    };
  }).sort((a, b) => a.distance_km - b.distance_km);
  return { items, destination: center.display_name, source: "OpenStreetMap" };
}

function App() {
  const [initialSharedPlace] = useState(sharedPlaceFromUrl);
  const [destination, setDestination] = useState(() => initialSharedPlace?.address || initialSharedPlace?.name || "");
  const [places, setPlaces] = useState(() => initialSharedPlace ? [initialSharedPlace] : []);
  const [selected, setSelected] = useState(initialSharedPlace);
  const [category, setCategory] = useState("All spots");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [summary, setSummary] = useState("");
  const [reviews, setReviews] = useState([]);
  const [name, setName] = useState("");
  const [text, setText] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [saved, setSaved] = useState(() => JSON.parse(localStorage.getItem("elsewhere-saved") || "[]"));
  const [status, setStatus] = useState("");

  const search = async e => {
    e?.preventDefault();
    if (!destination.trim()) return;
    setLoading(true); setError(""); setSummary(""); setSelected(null); setReviews([]);
    try {
      const data = await findPlaces(destination);
      setPlaces(data.items || []);
      if (!data.items?.length) setError("No matching places found. Try a city, neighborhood, or landmark.");
      if (data.items?.length) setSelected(data.items[0]);
    } catch (e) {
      setError(e.message.includes("Failed to fetch") ? "Connect the Elsewhere API to search places. See the repository README." : e.message);
    } finally { setLoading(false); }
  };
  const loadThread = async place => {
    setSelected(place); setSummary(""); setReviews([]);
  };
  useEffect(() => {
    if (!selected) return undefined;
    let active = true;
    setReviews([]);
    const loadNotes = async () => {
      try {
        const response = await fetch(`${API}/api/places/${encodeURIComponent(selected.id)}/reviews`);
        if (response.ok) {
          const notes = await response.json();
          if (active) setReviews(notes);
          return;
        }
      } catch { /* use local notes when running the static portfolio demo */ }
      if (active) setReviews(readLocalNotes(selected.id));
    };
    loadNotes();
    return () => { active = false; };
  }, [selected?.id]);

  const sharePlace = async place => {
    const url = placeShareUrl(place);
    try {
      if (navigator.share) {
        await navigator.share({ title: place.name, text: `Explore ${place.name}`, url });
        setStatus("Place shared.");
      } else if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(url);
        setStatus("Share link copied to clipboard.");
      } else {
        throw new Error("Sharing is not available in this browser.");
      }
    } catch (error) {
      if (error.name === "AbortError") return;
      setError(error.message || "Could not share this place.");
    }
  };
  const exportSavedPlaces = () => {
    const columns = ["Name", "Category", "Address", "Latitude", "Longitude", "Distance (km)", "Map link", "Share link"];
    const rows = saved.map(place => [
      csvCell(place.name, true), csvCell(place.category, true), csvCell(place.address, true),
      csvCell(place.lat), csvCell(place.lon), csvCell(place.distance_km),
      csvCell(place.osm_url || "", true), csvCell(placeShareUrl(place), true),
    ]);
    const content = [columns.map(value => csvCell(value)).join(","), ...rows.map(row => row.join(","))].join("\r\n");
    const blobUrl = URL.createObjectURL(new Blob([content], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = blobUrl;
    link.download = "elsewhere-saved-places.csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
    setStatus(`Exported ${saved.length} saved ${saved.length === 1 ? "place" : "places"}.`);
  };
  const showSavedPlaces = () => {
    setPlaces(saved);
    setCategory("Local favorites");
    setDestination("Saved places");
    setSelected(saved[0] || null);
    setError("");
    setStatus(saved.length ? "" : "Save places while exploring to see them here.");
  };
  const getGuide = async () => {
    if (!selected) return;
    setSummary("Finding local context...");
    try {
      const response = await fetch(`${API}/api/places/guide`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ place: selected }) });
      const data = await response.json(); setSummary(data.text || "No guide available.");
    } catch { setSummary("Start the Elsewhere API to build a grounded local guide."); }
  };
  const postTip = async e => {
    e.preventDefault();
    if (!selected || !name.trim() || !text.trim()) return;
    const payload = { display_name: name, text, source_url: sourceUrl || null, created_at: new Date().toISOString(), reactions: 0 };
    try {
      const response = await fetch(`${API}/api/places/${encodeURIComponent(selected.id)}/reviews`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...payload, tip_type: "local_tip" })
      });
      if (response.ok) { const review = await response.json(); setReviews(current => [review, ...current]); setText(""); setSourceUrl(""); return; }
    } catch { /* use local notes when the API is not configured */ }
    const next = [payload, ...readLocalNotes(selected.id)];
    writeLocalNotes(selected.id, next); setReviews(next); setText(""); setSourceUrl("");
    setError("Tip saved in this browser only. Start the API for shared community threads.");
  };
  const react = async review => {
    if (!review.id) {
      const next = reviews.map(item => item === review ? { ...item, reactions: (item.reactions || 0) + 1 } : item);
      writeLocalNotes(selected.id, next); setReviews(next); return;
    }
    try {
      const response = await fetch(`${API}/api/reviews/${review.id}/reactions`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reaction: "helpful", actor_key: actorId() })
      });
      if (response.ok) {
        const counts = await response.json();
        setReviews(items => items.map(item => item.id === review.id ? { ...item, reactions: counts.helpful || 0 } : item));
      }
    } catch { setError("Reaction could not be shared because the community API is unavailable."); }
  };
  const toggleSave = place => {
    const wasSaved = saved.some(item => item.id === place.id);
    const next = wasSaved ? saved.filter(item => item.id !== place.id) : [...saved, place];
    setSaved(next); localStorage.setItem("elsewhere-saved", JSON.stringify(next));
    const tags = place.tags || {};
    fetch(`${API}/api/places/feedback`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        place_id: place.id, distance_km: place.distance_km || 0, tag_count: Object.keys(tags).length,
        has_description: Boolean(place.description), community_notes: place.community_count || 0,
        has_wikipedia: Boolean(tags.wikipedia || place.wikipedia_url), relevant: !wasSaved
      })
    }).then(response => {
      if (!response.ok) setError("Place saved in this browser; shared ranking feedback needs the API.");
    }).catch(() => setError("Place saved in this browser; shared ranking feedback needs the API."));
  };
  const filtered = places.filter(place => {
    if (category === "All spots") return true;
    if (category === "Local favorites") return saved.some(item => item.id === place.id);
    return place.category?.toLowerCase().includes(category.split(" ")[0].toLowerCase());
  });

  return <div className="travel-app">
    <header className="top"><a className="logo" href="#"><span><Compass size={21}/></span>elsewhere</a><nav><a className="current">Explore</a><a href="#community">Community</a><a href="#about">How it works</a></nav><div className="top-actions"><button className="saved-top" onClick={showSavedPlaces}><Bookmark size={15}/> Saved <b>{saved.length}</b></button><button className="export-top" onClick={exportSavedPlaces} disabled={!saved.length}><Download size={15}/> Export</button></div></header>
    <main>
      <section className="hero">
        <div className="hero-copy"><p className="kicker"><span></span> TRAVEL WITH A LITTLE MORE CURIOSITY</p><h1>Find the places<br/>between the <em>highlights.</em></h1><p className="hero-sub">Skip the obvious. Find small gardens, quiet viewpoints, neighborhood art, and local stories—grounded in open map data and community tips.</p>
          <form onSubmit={search} className="destination-search"><MapPin size={19}/><input aria-label="Destination" value={destination} onChange={e => setDestination(e.target.value)} placeholder="Where are you headed? Try Portland, Oregon"/><button disabled={loading}>{loading ? "Looking..." : <><Search size={16}/> Find places</>}</button></form>
          <div className="trust-line"><span><Navigation size={13}/> OpenStreetMap places</span><span><MessageCircle size={13}/> Community tips</span><span><Sparkles size={13}/> AI itinerary assist</span></div>
        </div>
        <div className="hero-image"><div className="photo-overlay"></div><span className="image-label"><MapPin size={14}/> little discoveries, everywhere</span><div className="map-stamp"><span>45°31′12″N</span><span>122°40′33″W</span><Compass size={22}/></div></div>
      </section>
      <section className="results">
        <div className="result-heading"><div><p className="kicker">GO A LITTLE FURTHER</p><h2>{places.length ? `Around ${destination}` : "Places with a story"}</h2></div><div className="result-count">{places.length} {places.length === 1 ? "place" : "places"} {places.length ? "found" : "to discover"}</div></div>
        <div className="category-row">{categories.map(item => <button key={item} className={category === item ? "chosen" : ""} onClick={() => setCategory(item)}>{item}</button>)}</div>
        {error && <div className="error">{error}</div>}
        {status && <div className="status" role="status">{status}</div>}
        {!places.length && !loading && !error && <div className="empty-state"><div><Compass size={29}/></div><strong>Pick a place to begin exploring</strong><p>Search a destination to discover nearby parks, heritage sites, viewpoints, and community-added tips.</p></div>}
        {loading && <div className="loading">Finding places around {destination}…</div>}
        <div className="place-layout">
          <div className="place-list">{filtered.map(place => <button key={place.id} className={`place-card ${selected?.id === place.id ? "active" : ""}`} onClick={() => loadThread(place)}>
            <div className="place-icon"><MapPin size={20}/></div><div className="place-main"><div className="place-label">{place.category || "Local spot"} <span>·</span> {place.source || "OpenStreetMap"}</div><h3>{place.name}</h3><p>{place.description || place.address}</p><div className="place-meta"><span>{place.distance_km != null ? `${place.distance_km} km away` : "Nearby"}</span><span>{place.community_count || 0} community notes</span></div></div>
            <span className="save-place" onClick={e => { e.stopPropagation(); toggleSave(place); }}><Bookmark size={16} fill={saved.some(item => item.id === place.id) ? "currentColor" : "none"}/></span>
          </button>)}</div>
          {selected && <aside className="place-detail" id="community">
            <div className="detail-map"><div className="map-grid"></div><span className="map-pin"><MapPin size={22} fill="currentColor"/></span><span className="map-caption">Mapped with OpenStreetMap</span></div>
            <div className="detail-body"><p className="place-label">{selected.category} · Open data</p><h3>{selected.name}</h3><p>{selected.description || selected.address}</p><div className="detail-actions"><a href={selected.osm_url} target="_blank" rel="noreferrer">Open map <ArrowRight size={14}/></a>{selected.wikipedia_url && <a href={selected.wikipedia_url} target="_blank" rel="noreferrer">Reference <ArrowRight size={14}/></a>}<button onClick={getGuide}><Sparkles size={14}/> Local guide</button><button onClick={() => sharePlace(selected)}><Share2 size={14}/> Share place</button></div>
              {summary && <div className="guide-box">{summary}</div>}
              <form className="tip-form" onSubmit={postTip}><label>Share a local tip</label><input value={name} onChange={e => setName(e.target.value)} placeholder="Your name" required/><textarea value={text} onChange={e => setText(e.target.value)} placeholder="What should visitors know?" required/><input type="url" value={sourceUrl} onChange={e => setSourceUrl(e.target.value)} placeholder="Optional public blog/article link"/><button><Send size={14}/> Post to this place</button></form>
              <div className="thread-title"><strong>Community thread</strong><span>{reviews.length} notes</span></div>
              {reviews.map((review, index) => <Tip key={review.id || index} review={review} onReact={() => react(review)}/>)}
              {!reviews.length && <p className="no-tips">No tips yet for this place. Share a useful detail for the next visitor.</p>}
            </div>
          </aside>}
        </div>
      </section>
      <section className="about" id="about"><div><p className="kicker">A MORE THOUGHTFUL MAP</p><h2>Small places.<br/><em>Better stories.</em></h2></div><p>Elsewhere combines OpenStreetMap features with public reference material and tips contributed by travelers. Results are suggestions—not guarantees of access, safety, or current conditions. Always check official local guidance before visiting.</p></section>
    </main>
    <footer><span>elsewhere · Explore thoughtfully</span><span>Map data © OpenStreetMap contributors · Content sources are attributed</span></footer>
  </div>;
}

function Tip({ review, onReact }) {
  return <article className="tip"><div className="tip-head"><span className="tip-avatar">{review.display_name?.slice(0, 1).toUpperCase()}</span><strong>{review.display_name}</strong><time>{new Date(review.created_at).toLocaleDateString()}</time></div><p>{review.text}</p>{review.source_url && <a className="tip-source" href={review.source_url} target="_blank" rel="noreferrer">Source link ↗</a>}<button className="tip-react" onClick={onReact}><ThumbsUp size={13}/> Helpful <span>{review.reactions || 0}</span></button></article>;
}

export default App;
