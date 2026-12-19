import type { MetadataRoute } from 'next';

const site = 'https://jaimefg19034.github.io/Client-One';

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [{ userAgent: '*', allow: '/', disallow: ['/dashboard/', '/auth/'] }],
    sitemap: site + '/sitemap.xml',
    host: site,
  };
}
