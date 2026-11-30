from pathlib import Path

from lxml import etree

NS = "http://hl7.org/fhir"

# Blaze loads a few large transactions much faster than many small ones, and
# much faster than batches, whose entries it handles one by one
ENTRIES_PER_BUNDLE = 1000


def merge(source: Path, target: Path) -> int:
    """Merges obds2fhir's bundles, one per patient, into transactions of about
    ENTRIES_PER_BUNDLE entries. Returns how many it wrote. A transaction may hold
    each resource only once, which holds as long as no two of obds2fhir's
    bundles have the same patient."""
    target.mkdir(parents=True)
    count = 0
    entries: list[etree._Element] = []
    for path in sorted(source.glob("*.xml")):
        for entry in etree.parse(path).getroot().iterfind(f"{{{NS}}}entry"):
            # obds2fhir creates the vital status only if there is none yet. The
            # data is loaded into a Blaze emptied by deleting, and Blaze counts
            # deleted resources as existing, so the condition would fail.
            for condition in entry.iterfind(f"{{{NS}}}request/{{{NS}}}ifNoneMatch"):
                condition.getparent().remove(condition)  # type: ignore[union-attr]
            entries.append(entry)
        if len(entries) >= ENTRIES_PER_BUNDLE:
            write(target / f"{count:05}.xml", entries)
            count += 1
            entries = []
    if entries:
        write(target / f"{count:05}.xml", entries)
        count += 1
    return count


def write(path: Path, entries: list[etree._Element]) -> None:
    bundle = etree.Element(f"{{{NS}}}Bundle", nsmap={None: NS})
    etree.SubElement(bundle, f"{{{NS}}}type", value="transaction")
    bundle.extend(entries)
    etree.ElementTree(bundle).write(path, xml_declaration=True, encoding="UTF-8")
