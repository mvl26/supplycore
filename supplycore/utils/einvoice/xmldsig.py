"""Kiểm tra chữ ký số XMLDSig của người bán trên hóa đơn điện tử (F33-E2): giá trị băm từng Reference và
SignatureValue theo khóa công khai trong chứng thư X509 kèm theo; hạn chứng thư, MST, tổ chức cấp (UX-D10-01).
Chưa xác minh chữ ký của CA trên chứng thư (chuỗi) — chỉ so tên tổ chức cấp với danh sách tin cậy cấu hình."""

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


def _digits(v):
    import re
    return re.sub(r"[^0-9]", "", v or "")


def _trusted_cas():
    """UX-D10-01: danh sách CA tin cậy (tùy chọn) — site_config `einvoice_trusted_ca`: list chuỗi con của tên tổ chức cấp."""
    try:
        import frappe
        v = frappe.conf.get("einvoice_trusted_ca") or []
    except Exception:  # noqa: BLE001
        v = []
    return [x for x in ([v] if isinstance(v, str) else v) if x]


def check_certificate(cert, invoice_date=None, seller_tax_id=None):
    """UX-D10-01: hạn chứng thư tại ngày lập, MST trong chứng thư = MST người bán, CA cấp.
    Trả (ok, note_lỗi_hoặc_cảnh_báo)."""
    import datetime
    import re
    if invoice_date:
        d = invoice_date if isinstance(invoice_date, datetime.date) else datetime.date.fromisoformat(str(invoice_date)[:10])
        nb = getattr(cert, "not_valid_before_utc", None) or cert.not_valid_before
        na = getattr(cert, "not_valid_after_utc", None) or cert.not_valid_after
        if d < nb.date() or d > na.date():
            return False, "Chứng thư số không còn hiệu lực tại ngày lập {0} (hiệu lực {1} – {2})".format(
                d.strftime("%d/%m/%Y"), nb.strftime("%d/%m/%Y"), na.strftime("%d/%m/%Y"))
    subject = cert.subject.rfc4514_string()
    if seller_tax_id:
        want = _digits(seller_tax_id)
        found = {_digits(m) for m in re.findall(r"\d[\d\-]{8,}\d", subject)}
        if want not in found:
            return False, "MST trên chứng thư ({0}) không khớp MST người bán {1}".format(
                ", ".join(sorted(found)) or "không ghi MST", seller_tax_id)
    issuer = cert.issuer.rfc4514_string()
    self_signed = cert.issuer == cert.subject
    cas = _trusted_cas()
    if cas:
        if self_signed or not any(c.lower() in issuer.lower() for c in cas):
            return False, "Chứng thư {0} không do tổ chức chứng thực tin cậy cấp ({1})".format(
                "tự ký" if self_signed else "", issuer[:120]).replace("  ", " ")
        return True, ""
    try:
        import frappe
        accept = frappe.conf.get("einvoice_test_mode")  # môi trường thử nghiệm (site_config): chấp nhận như trước
    except Exception:  # noqa: BLE001
        accept = False
    if accept:
        return True, " (cảnh báo: chứng thư tự ký)" if self_signed else " (chưa cấu hình danh sách CA tin cậy — chưa kiểm tổ chức cấp)"
    # UX-RT-G4 D10-01: chưa cấu hình danh sách CA tin cậy → chứng thư tự ký không hợp lệ; chứng thư khác "Chưa xác minh CA"
    # (hợp lệ về chữ ký nhưng không tự tạo hóa đơn mua — kế toán xem xét)
    # UX-V31-C5 (BA chốt 22/12): chưa cấu hình CA tin cậy → chứng thư tự ký chỉ CẢNH BÁO (không tự tạo hóa đơn mua, kế toán
    # xem xét); production bắt buộc cấu hình einvoice_trusted_ca — khi đó chứng thư tự ký bị chặn (nhánh `if cas` ở trên)
    if self_signed:
        return True, " (cảnh báo: chứng thư tự ký — Chưa xác minh CA, quản trị chưa cấu hình danh sách tổ chức chứng thực tin cậy)"
    return True, " (Chưa xác minh CA — quản trị chưa cấu hình danh sách tổ chức chứng thực tin cậy)"


def verify(root, invoice_date=None, seller_tax_id=None):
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
        ok, extra = check_certificate(cert, invoice_date, seller_tax_id)  # UX-D10-01
        if not ok:
            return True, False, extra
        return True, True, f"Hợp lệ — {subject[:200]}{extra}"
    except Exception as e:  # noqa: BLE001 — mọi lỗi xác minh đều là chữ ký không hợp lệ
        return True, False, f"Chữ ký không hợp lệ: {type(e).__name__} {str(e)[:150]}"
