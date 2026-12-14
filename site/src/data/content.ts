// All site copy lives here. Facts come from the app's own pages (Data, FAQ, Privacy, About).
// Stage naming rule: two words, Title Case, "<what it works on> <what it produces>".

export const STAGES = [
  { id: "scan", name: "Library Scan", purpose: "Finds your photo files and gives each one a permanent fingerprint." },
  { id: "exif", name: "Metadata Extraction", purpose: "Reads the date, time, and GPS position saved inside each photo." },
  { id: "thumb", name: "Preview Generation", purpose: "Makes small previews so browsing stays fast." },
  { id: "embed_img", name: "Visual Indexing", purpose: "Turns each photo into numbers so a search can find look-alikes." },
  { id: "faces", name: "Face Grouping", purpose: "Finds faces and groups the same person across years." },
  { id: "places", name: "Place Resolution", purpose: "Matches GPS positions to real places, offline." },
  { id: "consolidate", name: "Memory Consolidation", purpose: "Joins everything into people, trips, places, and facts, each linked to its photos." },
] as const;

export const STEPS = [
  { title: "Pick your photo folders", why: "A folder picker in a setup wizard. PixelPal only reads your photos and never changes them." },
  { title: "Let it read your photos", why: "It reads dates and GPS, finds faces, and groups them into people. You can pause and continue." },
  { title: "Name your people", why: "Open a person, give a name, fix a wrong face with one click. Your correction always wins." },
  { title: "Ask", why: "Ask who, when, or where, or describe a photo. Every answer shows the photos behind it." },
] as const;

export const FAQ = [
  ["Does PixelPal upload my photos?", "No. It runs on your computer and has no cloud channel. The app opens only on 127.0.0.1, with a new token each launch."],
  ["Where is my data stored?", "In one encrypted database file. The key sits in the Windows keyring, not in the file. The Data page lists what it holds."],
  ["Does it change or move my photos?", "No. Scan only reads. Each photo is known by its content hash, so a moved or renamed photo is still the same photo."],
  ["How does it answer a question?", "It turns your question into a plan, looks up matching facts and photos, and writes a short answer. Every answer lists its sources, and the Why page shows the path down to photo ids."],
  ["What if it is wrong?", "Open Review. It asks about doubtful people and places one at a time. Your answer is saved as a correction and wins over automatic results from then on."],
  ["How do I delete something for good?", "Use Forget for a photo or a person. It removes the data from every table and writes a record in the audit log. The facts are rebuilt automatically."],
  ["Which languages can I ask in?", "English and Hinglish."],
  ["Why is indexing slow?", "Each photo goes through several steps: dates, faces, places, and more. The Jobs page shows progress. You can stop and continue later. It resumes where it stopped."],
  ["Which platforms are supported?", "PixelPal is in building. Windows comes first, then Android. Mac is planned after that. Join the waitlist to get one email when the first version is ready."],
] as const;

export const STORED = [
  ["Photo records", "File path, content hash, date, GPS if the photo has it. Not a copy of the photo.", "Forget a photo"],
  ["Thumbnails and vectors", "Small previews and number lists used for search.", "Removed with the photo"],
  ["People", "Face vectors and the names you gave.", "Forget a person"],
  ["Places, trips, facts", "Built from the rows above. Each fact links back to its photos.", "Rebuilt automatically"],
  ["Corrections", "What you fixed. They win over automatic results.", "Kept with your data"],
  ["Audit log", "Each forget, with the time.", "Kept on purpose"],
] as const;

export const NEVER = [
  "A copy of your original photos.",
  "Anything sent to a cloud service. The current version has no cloud channel.",
];

export const PRIVACY = [
  ["Summary", "PixelPal keeps your photo memory on your computer. It sends nothing to any server."],
  ["What PixelPal stores", "Records about your photos: file path, content hash, date, place, and faces. The Data page has the full list."],
  ["Where it is stored", "In one encrypted database file on your disk. The key is in the Windows keyring. The app listens on 127.0.0.1 only. Another computer cannot open it."],
  ["What leaves your computer", "Nothing. This version has no cloud channel. If one is added later, each call will be written to the audit log."],
  ["Deleting your data", "Forget removes a photo or a person from every table, and a check confirms that no trace remains. You can also delete the database file."],
  ["The waitlist", "If you join the waitlist, we store your email address and the date you joined, in a database at our hosting provider. We use it only to email you once when PixelPal is ready. We do not track you, and the site sets no cookies. To be removed, ask us and we will delete your email."],
  ["This website", "It has no analytics, no cookies, and no ads. Your theme and sidebar choice are saved in your browser only."],
] as const;

export const ABOUT = [
  ["Why it exists", "Photo galleries grow until nobody can find anything. Folders and dates do not answer “who was with me at Diwali?” PixelPal reads your photos once and builds a memory that can."],
  ["How it is built", "Python and SQLite, with local models for faces and search. The memory builds in layers: photos, people, places, trips, then facts. Each layer can be rebuilt from the ones below it plus your corrections."],
  ["A learning project", "PixelPal is also a way to learn. The owner builds each layer step by step, and each decision is written down with its reason."],
] as const;

export const PRINCIPLES = [
  ["Local first", "Your photos and your memory stay on your computer."],
  ["Sources for every answer", "You can always see which photos support a fact."],
  ["You correct, it obeys", "A correction beats any automatic result."],
  ["Nothing leaves your computer", "No cloud, no account, no upload."],
] as const;

// Sample answers for the hero demo, in tab order. `g` lists Unsplash photo ids (see lib/photos.ts).
export const SAMPLES = {
  where: { q: "Where did we go in May 2022?", h: "Lysefjord, Norway, for 5 days.", p: "One trip of 86 photos, 8 to 12 May 2022. The place came from photo GPS and one name you gave.", g: [1015, 1018, 1035, 1039], src: "Sources: 86 photos" },
  look: { q: "Mountains by the water", h: "24 photos found.", p: "Found by what the photos look like, not by their names.", g: [1015, 1018, 1035, 1039], src: "Sources: 24 photos" },
  who: { q: "Who was with me last summer?", h: "Aarav, Meera, and Dadi.", p: "Found in 8 photos from June 2023. All three are named people you confirmed.", g: [1001, 1012, 453, 1013, 64, 65, 1011, 291], src: "Sources: 8 photos" },
} as const;
