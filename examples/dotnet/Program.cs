using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text.Json;

// Example: Integrating the RAG Platform REST API from C# / .NET
var baseUrl = Environment.GetEnvironmentVariable("RAG_BASE_URL") ?? "http://localhost:8000/api/v1";
var apiKey = Environment.GetEnvironmentVariable("RAG_API_KEY") ?? "change-me-dev-key";
var projectId = "dotnet-demo";
var filePath = args.Length > 0 ? args[0] : "sample.txt";

using var http = new HttpClient { BaseAddress = new Uri(baseUrl.TrimEnd('/') + "/") };
http.DefaultRequestHeaders.Add("X-API-Key", apiKey);

if (!File.Exists(filePath))
{
    await File.WriteAllTextAsync(filePath, "The RAG Platform exposes a language-agnostic REST API over HTTP and Docker.");
}

// 1. Upload document
using var form = new MultipartFormDataContent();
await using var fileStream = File.OpenRead(filePath);
var fileContent = new StreamContent(fileStream);
fileContent.Headers.ContentType = new MediaTypeHeaderValue("text/plain");
form.Add(fileContent, "file", Path.GetFileName(filePath));

var uploadResp = await http.PostAsync($"data/upload/{projectId}", form);
uploadResp.EnsureSuccessStatusCode();
var uploadJson = await uploadResp.Content.ReadFromJsonAsync<JsonElement>();
var fileId = uploadJson.GetProperty("file_id").GetString();
Console.WriteLine($"Uploaded file_id: {fileId}");

// 2. Process & chunk document
var processResp = await http.PostAsJsonAsync($"data/process/{projectId}", new
{
    file_id = fileId,
    chunk_size = 500,
    overlap_size = 50,
    chunking_strategy = "recursive",
    do_reset = 0
});
processResp.EnsureSuccessStatusCode();
Console.WriteLine($"Process: {await processResp.Content.ReadAsStringAsync()}");

// 3. Push embeddings into Vector DB
var pushResp = await http.PostAsJsonAsync($"nlp/index/push/{projectId}", new { do_reset = 1 });
pushResp.EnsureSuccessStatusCode();
Console.WriteLine($"Index: {await pushResp.Content.ReadAsStringAsync()}");

// 4. Ask a RAG question with source citations and session memory
var askResp = await http.PostAsJsonAsync($"nlp/index/answer/{projectId}", new
{
    text = "How can non-Python apps integrate with the RAG Platform?",
    limit = 3,
    session_id = "dotnet-session-1",
    include_sources = true
});
askResp.EnsureSuccessStatusCode();
var askJson = await askResp.Content.ReadFromJsonAsync<JsonElement>();
Console.WriteLine($"Answer: {askJson.GetProperty("answer").GetString()}");
Console.WriteLine($"Sources: {askJson.GetProperty("sources")}");
