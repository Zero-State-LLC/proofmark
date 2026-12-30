func load_user(raw):
    var data = JSON.parse_string(raw)
    data["name"] = "Ada"
    return data

var status: String = "pending"
