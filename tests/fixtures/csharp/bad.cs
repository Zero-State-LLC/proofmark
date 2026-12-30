using System.Collections.Generic;
using Newtonsoft.Json.Linq;

public class Loader {
    public Dictionary<string, object> Load(string raw) {
        dynamic parsed = Newtonsoft.Json.JsonConvert.DeserializeObject<dynamic>(raw);
        JObject obj = JObject.Parse(raw);
        return new Dictionary<string, object>();
    }

    public string status;
}
