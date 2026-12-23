import hashlib, re, json, io, subprocess
from pathlib import Path
import pymupdf
from PIL import Image
from .config import MANUAL, WORK
from .security import digest

GROUPS=["reader","technician"]
def sha_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def chunks(text, size=1000, overlap=150):
    text=re.sub(r"\s+"," ",text).strip()
    for i in range(0,len(text),size-overlap):
        yield text[i:i+size]
        if i+size>=len(text): break

def ocr_page(page):
    try:
        p=page.get_pixmap(matrix=pymupdf.Matrix(2,2),alpha=False)
        return subprocess.run(["tesseract","stdin","stdout","-l","eng"],input=p.tobytes("png"),
                              capture_output=True,timeout=40,check=True).stdout.decode("utf-8",errors="replace")
    except (FileNotFoundError,subprocess.SubprocessError):
        return ""

def extract(pdf=MANUAL):
    assets=WORK/"figures"
    assets.mkdir(exist_ok=True)
    doc_hash=sha_file(pdf)
    out=[]; warnings=[]
    with pymupdf.open(pdf) as doc:
        for i,page in enumerate(doc,1):
            text=page.get_text("text",sort=True).strip()
            # Remove the teacher's embedded QA list from indexed content to avoid evaluation leakage.
            if i==7:
                text=re.split(r"7\.\s*Jeu de questions",text,flags=re.I)[0]
            if len(text)<160:
                ocr=ocr_page(page)
                if len(ocr)>len(text): text=ocr
                else: warnings.append(f"Page {i}: no additional OCR text")
            def add(kind,ident,content,**extra):
                out.append(dict(id=ident, document_id="SAN-MAN-001", revision="1.1",
                                document_sha256=doc_hash,page=i,kind=kind,text=content,
                                access_groups=GROUPS, equipment="SAN-LAB-2000",**extra))
            for k,chunk in enumerate(chunks(text),1):
                if chunk: add("text",f"SAN-MAN-001:p{i}:T{k}",chunk)
            # Page seven contains the assessment question table, so only index its history via text.
            if i!=7:
                try:
                    for j,t in enumerate(page.find_tables().tables,1):
                        rows=t.extract()
                        if len(rows)<2: continue
                        header=" | ".join(str(v or "") for v in rows[0])
                        for k,row in enumerate(rows[1:],1):
                            line=" | ".join(str(v or "") for v in row)
                            if line.strip(" |"): add("table",f"SAN-MAN-001:p{i}:TAB{j}R{k}",header+" : "+line)
                except Exception as e:
                    warnings.append(f"Page {i} table extraction: {type(e).__name__}")
            seen=set()
            for j,item in enumerate(page.get_images(full=True),1):
                xref=item[0]
                if xref in seen: continue
                seen.add(xref)
                try:
                    payload=doc.extract_image(xref)
                    im=Image.open(io.BytesIO(payload["image"])).convert("RGB")
                    if min(im.size)<100: continue
                    ident=f"SAN-MAN-001:p{i}:IMG{j}"
                    path=assets/f"p{i:02d}_{j:02d}_{doc_hash[:8]}.png"
                    im.save(path)
                    figure=f"FIG-{i-1:02d}" if 2<=i<=6 else "Illustration"
                    # Caption is extracted, not hallucinated by a captioning model.
                    match=re.search(rf"{re.escape(figure)}\s*:[^\n]+",text,re.I)
                    caption=match.group(0) if match else f"{figure} — page {i} du manuel fictif"
                    add("image",ident,caption,figure=figure,image_file=path.name)
                except Exception as e:
                    warnings.append(f"Page {i}, image {j}: {type(e).__name__}")
    return out,{"document_sha256":doc_hash,"pages":len({r["page"] for r in out}),
                "text":sum(r["kind"]=="text" for r in out),
                "tables":sum(r["kind"]=="table" for r in out),
                "images":sum(r["kind"]=="image" for r in out),"warnings":warnings}
