"""Does DALIL 1.8.0 accept a value that its own quote contradicts? Read-only use of the released validator."""
import sys; sys.path.insert(0,sys.argv[1]); sys.dont_write_bytecode=True
from meta_engine.pipeline.extractor import validate_extracted_cell
from meta_engine.pipeline.pdf_parser import ParsedDocument,ParsedPage
from meta_engine.core.models import ExtractionField,FieldDataType
d=ParsedDocument(source_path="x",parser_name="t",total_pages=1,pages=[ParsedPage(page_number=1,markdown="Hypertension was present in 97 of 410 adults in the treatment arm.")])
f=ExtractionField(project_id="p",name="Events",data_type=FieldDataType.INTEGER)
for v in ("97","79"):
    r=validate_extracted_cell(f,raw_value=v,source_quote="Hypertension was present in 97 of 410 adults",page_number=1,parsed_doc=d); print(v,r.validation_status.value,"quote_verified",r.quote_verified,r.errors,r.warnings)
