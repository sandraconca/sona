import { describe, expect, it } from "vitest";

import { artistAlt, sizedImage } from "./images";

const ID = "7a642f7a662f4c94683ac038";

describe("variante de imagen al doble del tamaño en CSS", () => {
  it("portadas de Spotify: ≤ 150 px → 300, más → 640", () => {
    const small = `https://i.scdn.co/image/ab67616d00004851${ID}`;
    expect(sizedImage(small, 160)).toBe(`https://i.scdn.co/image/ab67616d0000b273${ID}`);
    expect(sizedImage(small, 72)).toBe(`https://i.scdn.co/image/ab67616d00001e02${ID}`);
    expect(sizedImage(`https://i.scdn.co/image/ab67616d0000b273${ID}`, 46)).toBe(`https://i.scdn.co/image/ab67616d00001e02${ID}`);
  });
  it("fotos de artista de Spotify", () => {
    expect(sizedImage(`https://i.scdn.co/image/ab6761610000f178${ID}`, 56)).toBe(`https://i.scdn.co/image/ab67616100005174${ID}`);
    expect(sizedImage(`https://i.scdn.co/image/ab6761610000f178${ID}`, 260)).toBe(`https://i.scdn.co/image/ab6761610000e5eb${ID}`);
  });
  it("fotos de artista con el formato antiguo de Spotify (sin variante de 300: la de 640)", () => {
    expect(sizedImage(`https://i.scdn.co/image/ab6772690000c46c${ID}`, 56)).toBe(`https://i.scdn.co/image/ab6772690000dd22${ID}`);
    expect(sizedImage(`https://i.scdn.co/image/ab67726900008f74${ID}`, 260)).toBe(`https://i.scdn.co/image/ab6772690000dd22${ID}`);
  });
  it("Last.fm: 300x300 o 770x0, en jpg", () => {
    const h = "19da7d92a5b2425bc281df74b7fe91a7";
    expect(sizedImage(`https://lastfm-img.freetls.fastly.net/i/u/64s/${h}.png`, 160))
      .toBe(`https://lastfm-img.freetls.fastly.net/i/u/770x0/${h}.jpg`);
    expect(sizedImage(`https://lastfm.freetls.fastly.net/i/u/300x300/${h}.png`, 48))
      .toBe(`https://lastfm.freetls.fastly.net/i/u/300x300/${h}.jpg`);
    expect(sizedImage(`https://lastfm.freetls.fastly.net/i/u/${h}.png`, 48))
      .toBe(`https://lastfm.freetls.fastly.net/i/u/300x300/${h}.jpg`);
  });
  it("otras URL, sin tocar; sin imagen, nulo", () => {
    expect(sizedImage("https://mosaic.scdn.co/640/abc", 50)).toBe("https://mosaic.scdn.co/640/abc");
    expect(sizedImage(`https://i.scdn.co/image/ab67706c0000da84${ID}`, 50)).toBe(`https://i.scdn.co/image/ab67706c0000da84${ID}`);
    expect(sizedImage(null, 50)).toBeNull();
  });
});

describe("¿foto de artista o portada?", () => {
  it("solo los prefijos de foto de Spotify son foto", () => {
    expect(artistAlt("Lorde", `https://i.scdn.co/image/ab6761610000e5eb${ID}`)).toBe("Foto de Lorde");
    expect(artistAlt("X", `https://i.scdn.co/image/ab6772690000c46c${ID}`)).toBe("Foto de X");
    expect(artistAlt("The Waterboys", `https://i.scdn.co/image/ab67616d0000b273${ID}`)).toBe("Imagen de The Waterboys");
    expect(artistAlt("Y", "https://lastfm.freetls.fastly.net/i/u/300x300/19da7d92a5b2425bc281df74b7fe91a7.png")).toBe("Imagen de Y");
    expect(artistAlt("Z", null)).toBe("Imagen de Z");
  });
});
