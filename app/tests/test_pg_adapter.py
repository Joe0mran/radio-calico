from app import _PGConnection


class _FakeCursor:
    def __init__(self):
        self.executed = None

    def execute(self, sql, params):
        self.executed = (sql, params)


class _FakeConnection:
    def __init__(self):
        self.cursor_obj = _FakeCursor()
        self.committed = False
        self.closed = False

    def cursor(self):
        return self.cursor_obj

    def commit(self):
        self.committed = True

    def close(self):
        self.closed = True


class TestPGConnectionAdapter:
    """Unit tests for _PGConnection against a fake connection -- no real
    Postgres needed, so these always run (see test_postgres_integration.py
    for the tests that need a real database, via `make test-postgres`)."""

    def test_translates_qmark_placeholders_to_pyformat(self):
        fake = _FakeConnection()
        wrapper = _PGConnection(fake)

        wrapper.execute("SELECT * FROM t WHERE a = ? AND b = ?", (1, 2))

        assert fake.cursor_obj.executed == ("SELECT * FROM t WHERE a = %s AND b = %s", (1, 2))

    def test_escapes_literal_percent_signs_before_translating_placeholders(self):
        fake = _FakeConnection()
        wrapper = _PGConnection(fake)

        wrapper.execute("SELECT * FROM t WHERE name LIKE 'foo%' AND id = ?", (1,))

        assert fake.cursor_obj.executed == ("SELECT * FROM t WHERE name LIKE 'foo%%' AND id = %s", (1,))

    def test_execute_defaults_to_no_params(self):
        fake = _FakeConnection()
        wrapper = _PGConnection(fake)

        wrapper.execute("SELECT 1")

        assert fake.cursor_obj.executed == ("SELECT 1", ())

    def test_execute_returns_the_cursor_for_fetchall_style_chaining(self):
        fake = _FakeConnection()
        wrapper = _PGConnection(fake)

        cur = wrapper.execute("SELECT 1")

        assert cur is fake.cursor_obj

    def test_commit_delegates_to_the_wrapped_connection(self):
        fake = _FakeConnection()
        wrapper = _PGConnection(fake)

        wrapper.commit()

        assert fake.committed is True

    def test_close_delegates_to_the_wrapped_connection(self):
        fake = _FakeConnection()
        wrapper = _PGConnection(fake)

        wrapper.close()

        assert fake.closed is True
