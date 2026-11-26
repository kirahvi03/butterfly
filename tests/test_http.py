import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from butterfly.server import Server


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = Server(0, Path(cls.temp.name) / 'http.sqlite3')
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join()
        cls.temp.cleanup()

    def request(self, path, payload=None, headers=None):
        data = json.dumps(payload).encode() if payload is not None else None
        request = Request(self.url + path, data=data,
                          headers={'Content-Type':'application/json', **(headers or {})})
        try:
            with urlopen(request, timeout=30) as response:
                return response.status, response.read()
        except HTTPError as e:
            return e.code, e.read()

    def test_run_history_retrieve_and_sensitivity(self):
        code, body = self.request('/api/runs', {'name':'HTTP test','config':{'population':30,'repetitions':3}})
        self.assertEqual(201, code)
        run = json.loads(body)
        self.assertEqual(200, self.request('/api/runs/'+run['id'])[0])
        self.assertEqual(200, self.request('/api/runs')[0])
        code, body = self.request('/api/sensitivity',{'run_id':run['id'],'parameter':'service_seconds'})
        self.assertEqual(200, code)
        self.assertEqual(3, len(json.loads(body)['results']))

    def test_static_invalid_input_and_cross_origin(self):
        self.assertEqual(200,self.request('/')[0])
        self.assertEqual(404,self.request('/%2e%2e/run.py')[0])
        self.assertEqual(400,self.request('/api/runs',{'config':{'population':-1}})[0])
        self.assertEqual(403,self.request('/api/runs',{}, {'Origin':'https://unrelated.example'})[0])
        self.assertEqual(403,self.request('/api/catalogue',headers={'Host':'unrelated.example'})[0])


if __name__ == '__main__':
    unittest.main()
