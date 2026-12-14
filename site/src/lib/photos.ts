// Sample photos: Unsplash images served by Lorem Picsum (Unsplash License: free to use).
const files = import.meta.glob("../photos/*.jpg", { eager: true, query: "?url", import: "default" }) as Record<string, string>;

export function photo(id: number): string {
  return files[`../photos/${id}.jpg`];
}
