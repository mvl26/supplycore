"""Kiểm tra chữ ký số XMLDSig của người bán trên hóa đơn điện tử (F33-E2): giá trị băm từng Reference và
SignatureValue theo khóa công khai trong chứng thư X509 kèm theo. Không xác minh chuỗi chứng thư tới CA."""

import base64
import hashlib

from lxml import etree

DS = "http://www.w3.org/2000/09/xmldsig#"
HASH = {"sha1": hashlib.sha1, "sha256": hashlib.sha256, "sha512": hashlib.sha512}


def _alg(uri):
    u = (uri or "").lower()
    for k in ("sha512", "sha256", "sha1"):
        if k in u:
            return k
    return "sha1"


def _c14n(el, method):
    m = (method or "").lower()
    return etree.tostring(el, method="c14n", exclusive="exc-c14n" in m, with_comments="withcomments" in m)


def _by_id(root, ident):
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for a in ("Id", "ID", "id"):
            if el.get(a) == ident:
                return el
    return None


def seller_signatures(root):
    sigs = []
    for el in root.iter("{%s}Signature" % DS):
        parent = el.getparent()
        pname = etree.QName(parent).localname if parent is not None else ""
        if pname in ("NBan", "DSCKS", "HDon") or not sigs:
            sigs.append(el)
    return sigs


def verify(root):
    """Trả (present, valid, note)."""
    sigs = seller_signatures(root)
    if not sigs:
        return False, False, "Không có chữ ký số người bán"
    sig = sigs[0]
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

        si = sig.find("{%s}SignedInfo" % DS)
        c14n_alg = si.find("{%s}CanonicalizationMethod" % DS).get("Algorithm")
        for ref in si.findall("{%s}Reference" % DS):
            uri = ref.get("URI") or ""
            target = _by_id(root, uri[1:]) if uri.startswith("#") else root
            if target is None:
                return True, False, f"Không thấy phần tử được ký {uri}"
            transforms = [t.get("Algorithm") for t in ref.findall("{%s}Transforms/{%s}Transform" % (DS, DS))]
            node = target
            if any("enveloped-signature" in (t or "") for t in transforms) and sig in list(target.iter()):
                node = etree.fromstring(etree.tostring(target))
                for s in node.iter("{%s}Signature" % DS):
                    s.getparent().remove(s)
                    break
            method = next((t for t in transforms if "c14n" in (t or "")), c14n_alg)
            dm = _alg(ref.find("{%s}DigestMethod" % DS).get("Algorithm"))
            digest = base64.b64encode(HASH[dm](_c14n(node, method)).digest()).decode()
            if digest != "".join((ref.findtext("{%s}DigestValue" % DS) or "").split()):
                return True, False, f"Giá trị băm không khớp ({uri or 'toàn văn'}) — nội dung đã bị sửa sau khi ký"
        cert_b64 = "".join((sig.findtext(".//{%s}X509Certificate" % DS) or "").split())
        if not cert_b64:
            return True, False, "Chữ ký không kèm chứng thư số"
        cert = x509.load_der_x509_certificate(base64.b64decode(cert_b64))
        sv = base64.b64decode("".join((sig.findtext("{%s}SignatureValue" % DS) or "").split()))
        h = {"sha1": hashes.SHA1(), "sha256": hashes.SHA256(), "sha512": hashes.SHA512()}[
            _alg(si.find("{%s}SignatureMethod" % DS).get("Algorithm"))]
        key = cert.public_key()
        data = _c14n(si, c14n_alg)
        if isinstance(key, rsa.RSAPublicKey):
            key.verify(sv, data, padding.PKCS1v15(), h)
        elif isinstance(key, ec.EllipticCurvePublicKey):
            key.verify(sv, data, ec.ECDSA(h))
        else:
            return True, False, "Thuật toán khóa chưa hỗ trợ"
        subject = cert.subject.rfc4514_string()
        return True, True, f"Hợp lệ — {subject[:200]}"
    except Exception as e:  # noqa: BLE001 — mọi lỗi xác minh đều là chữ ký không hợp lệ
        return True, False, f"Chữ ký không hợp lệ: {type(e).__name__} {str(e)[:150]}"
