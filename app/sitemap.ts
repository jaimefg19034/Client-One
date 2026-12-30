import type { MetadataRoute } from 'next';

export const dynamic = 'force-static';

const site = 'https://jaimefg19034.github.io/Client-One';

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    { url: site + '/', changeFrequency: 'monthly', priority: 1 },
  ];
}
