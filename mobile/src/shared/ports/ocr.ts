// Port: reads text from an image. Real adapter comes later (spike S7c).
export interface Ocr {
  read(imageUri: string): Promise<string>;
}
