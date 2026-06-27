type FileReaderHandler = (() => void) | null;

class NodeFileReader {
  public result: ArrayBuffer | string | null = null;
  public error: Error | null = null;
  public onloadend: FileReaderHandler = null;
  public onerror: FileReaderHandler = null;

  public readAsArrayBuffer(blob: Blob): void {
    blob.arrayBuffer()
      .then((buffer) => {
        this.result = buffer;
        setImmediate(() => this.onloadend?.());
      })
      .catch((error: Error) => {
        this.error = error;
        setImmediate(() => {
          if (this.onerror != null) {
            this.onerror();
          } else {
            this.onloadend?.();
          }
        });
      });
  }

  public readAsDataURL(blob: Blob): void {
    blob.arrayBuffer()
      .then((buffer) => {
        const base64 = Buffer.from(buffer).toString("base64");
        this.result = `data:${blob.type || "application/octet-stream"};base64,${base64}`;
        setImmediate(() => this.onloadend?.());
      })
      .catch((error: Error) => {
        this.error = error;
        setImmediate(() => {
          if (this.onerror != null) {
            this.onerror();
          } else {
            this.onloadend?.();
          }
        });
      });
  }
}

export function installNodeFileReader(): void {
  if (typeof globalThis.FileReader === "undefined") {
    globalThis.FileReader = NodeFileReader as unknown as typeof FileReader;
  }
}
