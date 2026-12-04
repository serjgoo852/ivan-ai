# Russian dictionary resources

This directory is reserved for machine-readable Russian language resources consumed by Ivan AI.

## Data categories

Keep separate, versioned datasets for:
- orthographic headwords and accepted variants;
- inflected forms and morphological tags;
- stress positions and orthoepic variants;
- pronunciation notes / phonetic forms where a source provides them;
- phrase-level punctuation and usage notes only where licensing permits.

Do not mix generated guesses with verified dictionary records.

## Required record metadata

Each imported dataset must document:
- original source and canonical URL;
- publisher/maintainer and dictionary edition or release;
- retrieval date and upstream revision;
- license and redistribution/attribution obligations;
- transformations applied during import;
- file format/schema version;
- SHA-256 checksum;
- known coverage gaps and editorial caveats.

## Suggested JSONL record shape

~~~json
{
  "schema_version": 1,
  "lemma": "звонить",
  "part_of_speech": "verb",
  "forms": [{"form": "звонит", "tags": ["present", "3sg"]}],
  "orthography": {"canonical": "звонить"},
  "stress": {"form": "звони́т", "syllable_index": 2, "status": "verified"},
  "pronunciation": {"ipa": null, "note": null, "status": "not_provided"},
  "source": {
    "name": "SOURCE NAME",
    "edition": "EDITION",
    "license": "LICENSE",
    "url": "https://example.invalid"
  }
}
~~~

The example is a schema illustration, not a real dictionary record. Never ship example.invalid as a source.

## Import policy

1. Select sources only after checking their actual license and redistribution rights.
2. Prefer authoritative academic or editorial sources for normative spelling and stress.
3. A morphology corpus is useful for inflection and tagging but is not, by itself, an authoritative orthoepic dictionary.
4. Do not scrape or bundle copyrighted dictionaries without permission.
5. Preserve source attribution and original record identifiers where allowed.
6. Validate UTF-8, schema, duplicate keys, malformed stress positions and impossible forms.
7. Build a deterministic lookup API with explicit verified, unverified, not_found and ambiguous outcomes.
8. Never silently treat not_found as proof that a word is wrong.

## Runtime integration target

The provider/bridge should be able to query:
- exact spelling and allowed variants;
- lemma and morphological analysis;
- inflected-form validity;
- stress for a specific word form;
- pronunciation metadata where available.

The post-generation checker should flag a likely error with evidence and context, then request a minimal correction. It must not blindly replace unknown names, dialect forms, quotations, code, URLs or foreign-language text.

**Current status:** directory contract only. No complete Russian dictionary is bundled yet.
