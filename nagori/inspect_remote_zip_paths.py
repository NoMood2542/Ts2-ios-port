#!/usr/bin/env python3
"""Read a remote ZIP64 central directory and report exact Sims 2 Windows data paths."""
from __future__ import annotations
import json
import struct
from pathlib import Path
from extract_remote_zip_members import RangeReader, URL

def inventory(reader):
    tail_size=min(reader.size,65557)
    tail_start=reader.size-tail_size
    tail=reader.read(tail_start,reader.size-1)
    eocd_pos=tail.rfind(b"PK\x05\x06")
    if eocd_pos<0: raise RuntimeError("EOCD not found")
    eocd=struct.unpack_from("<4s4H2IH",tail,eocd_pos)
    _,disk,cd_disk,n_disk,n_total,cd_size,cd_offset,comment=eocd
    absolute=tail_start+eocd_pos
    if n_total==0xffff or cd_size==0xffffffff or cd_offset==0xffffffff:
        loc=reader.read(absolute-20,absolute-1)
        sig,zipdisk,zipoff,disks=struct.unpack("<4sIQI",loc)
        if sig!=b"PK\x06\x07" or zipdisk or disks!=1: raise RuntimeError("Bad ZIP64 locator")
        rec=reader.read(zipoff,zipoff+55)
        v=struct.unpack("<4sQHHIIQQQQ",rec)
        sig,recsize,_,_,disk,cd_disk,n_disk,n_total,cd_size,cd_offset=v
        if sig!=b"PK\x06\x06" or disk or cd_disk: raise RuntimeError("Bad ZIP64 EOCD")
    elif disk or cd_disk: raise RuntimeError("Multi-disk archive")
    # The origin's reliable range window is 256 KiB; chunk the central directory.
    parts=[]
    cursor=cd_offset
    while cursor<cd_offset+cd_size:
        stop=min(cursor+256*1024,cd_offset+cd_size)-1
        parts.append(reader.read(cursor,stop))
        cursor=stop+1
    central=b"".join(parts)
    entries=[]
    pos=0
    while pos+46<=len(central):
        f=struct.unpack_from("<4sHHHHHHIIIHHHHHII",central,pos)
        if f[0]!=b"PK\x01\x02": break
        flags=f[3]
        comp=f[8]
        size=f[9]
        nl,el,cl=f[10],f[11],f[12]
        extra_start=pos+46+nl
        raw=central[pos+46:extra_start]
        extra=central[extra_start:extra_start+el]
        name=raw.decode("utf-8" if flags&0x800 else "cp437")
        cursor=0
        while cursor+4<=len(extra):
            tag,length=struct.unpack_from("<HH",extra,cursor)
            payload=extra[cursor+4:cursor+4+length]
            if tag==1:
                p=0
                if size==0xffffffff:
                    size=struct.unpack_from("<Q",payload,p)[0]
                    p+=8
                if comp==0xffffffff:
                    comp=struct.unpack_from("<Q",payload,p)[0]
                    p+=8
                break
            cursor+=4+length
        entries.append({"name":name,"size":size,"compressed_size":comp})
        pos=extra_start+el+cl
    if len(entries)!=n_total: raise RuntimeError(f"Entry count mismatch {len(entries)} != {n_total}")
    return entries,cd_size

def main():
    reader=RangeReader(URL)
    entries,cd_size=inventory(reader)
    names=[e["name"] for e in entries]
    controls=[n for n in names if n.lower().endswith("/tsdata/control/control0.dat") or n.lower()=="tsdata/control/control0.dat"]
    exes=[n for n in names if n.lower().endswith(("sims2ep9.exe","sims2.exe"))]
    dlls=[n for n in names if n.lower().endswith("ijl15.dll")]
    roots=sorted({n.split("/",1)[0] for n in names if "/" in n})
    largest=sorted(entries,key=lambda e:e["size"],reverse=True)[:20]
    oversized=[e for e in entries if e["size"]>0x7fffffff]
    interesting=[n for n in names if any(x in n.lower() for x in (
        "/tsdata/neighborhoods/","/tsdata/res/global/","/tsdata/res/objects/",
        "/tsdata/res/sims3d/","/tsdata/res/catalog/","/tsdata/res/textures/"))]
    report={
      "status":"PASS","archive_bytes":reader.size,"entries":len(names),
      "central_directory_bytes":cd_size,"range_requests":reader.requests,
      "max_member_bytes":largest[0]["size"] if largest else 0,
      "members_over_2gb":len(oversized),"largest_members":largest,
      "transferred_bytes":reader.bytes_read,"top_level_roots":roots,
      "control0_dat_paths":controls,"executable_paths":exes,"ijl15_paths":dlls,
      "representative_data_paths":interesting[:100],
      "note":"Central-directory inventory only; no proprietary member contents downloaded."
    }
    print(json.dumps(report,indent=2))
if __name__=="__main__": main()
