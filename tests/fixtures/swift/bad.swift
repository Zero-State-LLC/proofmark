import Foundation

func load(raw: Data) -> [String: Any] {
    let value = try! JSONSerialization.jsonObject(with: raw)
    return value as! [String: Any]
}

struct Job {
    var status: String
}
