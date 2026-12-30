import org.json.JSONObject

fun load(raw: String): Map<String, Any> {
    val obj = JSONObject(raw)
    val value = raw as Any
    return mapOf("id" to value)
}

fun widen(value: Any): Any {
    return value
}

data class Job(val status: String)
