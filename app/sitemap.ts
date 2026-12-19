import type { MetadataRoute } from 'next';

const site = 'https://jaimefg19034.github.io/Client-One';

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    { url: site + '/', changeFrequency: 'monthly', priority: 1 },
  ];
}
