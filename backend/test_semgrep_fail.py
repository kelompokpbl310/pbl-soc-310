from flask import Flask, request

app = Flask(__name__)

@app.route("/test-vuln")
def test_vuln():
    data = request.args.get("x")
    return eval(data)
