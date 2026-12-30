import type { MetadataRoute } from 'next';

export const dynamic = 'force-static';

const site = 'https://jaimefg19034.github.io/Client-One';

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [{ userAgent: '*', allow: '/', disallow: ['/Client-One/dashboard/', '/Client-One/auth/'] }],
    sitemap: site + '/sitemap.xml',
    host: site,
  };
}
