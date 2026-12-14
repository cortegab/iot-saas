/**
 * The public site's photographs (DESIGN.md §10): real, free-to-use pictures
 * in `public/marketing/photos/`, each credited on /photo-credits. CC BY and
 * CC BY-SA credits are a licence condition, so a photo never ships without
 * its entry here.
 */
import type { Locale } from "@iodriven/shared/i18n";

export type PhotoKey = "greenhouse-wide" | "greenhouse" | "pumps" | "cold-room-inside" | "machines" | "installer" | "developer";

export type Photo = {
  src: string;
  width: number;
  height: number;
  alt: Record<Locale, string>;
  credit: { author: string; licence: string; url: string };
};

export const PHOTOS: Record<PhotoKey, Photo> = {
  "greenhouse-wide": {
    src: "/marketing/photos/greenhouse-wide.jpg",
    width: 1024,
    height: 683,
    alt: {
      en: "Rows of lettuce growing in a long greenhouse tunnel, three people talking at the far end",
      es: "Hileras de lechugas en un invernadero de túnel largo, con tres personas conversando al fondo",
    },
    credit: { author: "USDA (USDAgov on Flickr)", licence: "Public domain", url: "https://www.flickr.com/photos/41284017@N08/44937873722" },
  },
  greenhouse: {
    src: "/marketing/photos/greenhouse.jpg",
    width: 1024,
    height: 683,
    alt: {
      en: "A grower in a straw hat walking between rows of kale in a greenhouse",
      es: "Un productor con sombrero de paja camina entre hileras de col rizada en un invernadero",
    },
    credit: { author: "U.S. Department of Agriculture, via rawpixel", licence: "CC0 1.0", url: "https://www.rawpixel.com/image/8735060" },
  },
  pumps: {
    src: "/marketing/photos/pumps.jpg",
    width: 1024,
    height: 616,
    alt: {
      en: "A row of blue water pumps and pipes in a pump station, an operator at the control panel",
      es: "Una fila de bombas de agua azules y tuberías en una estación de bombeo, con un operador en el tablero",
    },
    credit: { author: "USDA (USDAgov on Flickr)", licence: "Public domain", url: "https://www.flickr.com/photos/41284017@N08/17047828068" },
  },
  "cold-room-inside": {
    src: "/marketing/photos/cold-room-inside.jpg",
    width: 1600,
    height: 1065,
    alt: {
      en: "Inside a small walk-in cold room: boxes of tomatoes on a bench, shelving and the cooling unit on the wall",
      es: "Dentro de una pequeña cámara frigorífica: cajas de tomates sobre un banco, estantes y el equipo de frío en la pared",
    },
    credit: { author: "Dwight Sipler, Wikimedia Commons", licence: "CC BY 2.0", url: "https://commons.wikimedia.org/wiki/File:Walk-in_cooler_(3894648278).jpg" },
  },
  machines: {
    src: "/marketing/photos/machines.jpg",
    width: 1024,
    height: 768,
    alt: {
      en: "A milling cutter machining a metal part, surrounded by chips",
      es: "Una fresa mecanizando una pieza de metal, rodeada de virutas",
    },
    credit: { author: "rawpixel", licence: "CC0 1.0", url: "https://www.rawpixel.com/image/5943482" },
  },
  installer: {
    src: "/marketing/photos/installer.jpg",
    width: 1600,
    height: 1207,
    alt: {
      en: "An installer in a hard hat and safety vest working on solar panels on a roof",
      es: "Un instalador con casco y chaleco de seguridad trabajando en paneles solares sobre un techo",
    },
    credit: { author: "Destin Bavibidila Mario, Wikimedia Commons", licence: "CC0", url: "https://commons.wikimedia.org/wiki/File:Destin_Bavibidila_Mario_installing_solar_panels_in_Kinshasa_DRC.jpg" },
  },
  developer: {
    src: "/marketing/photos/developer.jpg",
    width: 1600,
    height: 685,
    alt: {
      en: "An ESP32 board on a breadboard next to a USB power meter",
      es: "Una placa ESP32 en una protoboard junto a un medidor de energía USB",
    },
    credit: { author: "King of Pwnt, Wikimedia Commons", licence: "CC0", url: "https://commons.wikimedia.org/wiki/File:ESP32_SH1106_Power-Meter_01.jpg" },
  },
};
