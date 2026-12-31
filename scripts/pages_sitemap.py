"""Export only navigable public reader routes for Google Search Console."""
import json
from pathlib import Path
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

pages = Path(__file__).resolve().parents[1] / 'pages'
dataset = json.loads((pages / 'data/reader.json').read_text(encoding='utf-8'))
root = 'https://zz11ss11zz.github.io/AIwiki/'
urls = {root + 'community-public.html'}
for locale in ('', 'zh/'):
    base = root + locale
    urls.update([base, base + 'references.html'])
    for kind in ('article', 'field'):
        urls.update(base + '?' + urlencode({kind: row['id']}) for row in dataset[kind + 's'])
tree = ET.Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
for url in sorted(urls):
    ET.SubElement(ET.SubElement(tree, 'url'), 'loc').text = url
ET.indent(tree)
ET.ElementTree(tree).write(pages / 'sitemap.xml', encoding='utf-8', xml_declaration=True)
print('Sitemap URLs:', len(urls))
