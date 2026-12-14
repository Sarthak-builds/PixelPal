// Port: turns text into a unit-length vector. Real model adapters come later (spike S7b).
export interface Embedder {
  readonly dim: number;
  embedText(text: string): Promise<number[]>;
}
