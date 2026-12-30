import pymupdf


def pdf(text, password=False):
    with pymupdf.open() as file:
        page = file.new_page()
        page.insert_textbox((35, 35, 510, 750), text)
        if password:
            return file.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="fixture"
            )
        return file.tobytes()


BASE = "/api/exchange"
SAFE = pdf(
    "Annual leave policy for staff. Employees receive twenty days of annual leave."
)


def publish(c, path, body):
    rid = c(path + "/requests?release=true", body=body)["id"]
    return BASE + f"/apply/{rid}"


def draft(c, url, user="guest"):
    return BASE + "/mine/" + str(c(url + "/start", user, {})["id"])


def upload(
    c,
    url,
    role="guest",
    idx=0,
    content=SAFE,
    name="file.pdf",
    replace=None,
    status=None,
):
    data = {"requirement": idx, "version": c(url, role)["version"]}
    if replace:
        data["replace"] = replace
    return c(
        url + "/upload",
        role,
        status=status,
        data=data,
        files={"file": (name, content, "application/pdf")},
    )


def action(c, path, key, user="owner", status=None, **fields):
    return c(
        path + "/" + key, user, dict(version=c(path, user)["version"], **fields), status
    )
