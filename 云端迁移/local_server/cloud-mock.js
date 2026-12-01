/**
 * 云端 SDK 的本地模拟适配器
 * 暴露与 @tencent-ai/workbuddy-cloud-sdk 同名接口，业务页面代码无需修改。
 * 切换到真实云端时：把 index.html 里本文件的 <script> 换成云端 CDN 即可。
 */
(function (global) {
  'use strict';
  var API = location.origin + '/api';
  var TOKEN_KEY = 'haishi_mock_token';

  function token() { return localStorage.getItem(TOKEN_KEY); }

  async function req(path, opts) {
    opts = opts || {};
    var headers = Object.assign({ 'Content-Type': 'application/json' }, opts.headers || {});
    var t = token();
    if (t) headers.Authorization = 'Bearer ' + t;
    var res;
    try {
      res = await fetch(API + path, {
        method: opts.method || 'GET',
        headers: headers,
        body: opts.body
      });
    } catch (e) {
      return { data: null, error: new Error('无法连接本地服务：' + e.message) };
    }
    var text = await res.text();
    var body = null;
    if (text) { try { body = JSON.parse(text); } catch (e) { body = null; } }
    if (!res.ok) {
      var err = new Error((body && body.error) || ('HTTP ' + res.status));
      err.status = res.status;
      return { data: null, error: err };
    }
    return { data: body, error: null, headers: res.headers };
  }

  // 认证端点本身返回 {data, error} 信封，req 已包一层，这里解开一层，
  // 保持与云端 SDK 的 cloud.auth.*() 返回形状一致。
  async function authReq(path, opts) {
    var res = await req(path, opts);
    if (res.error) return { data: null, error: res.error };
    var env = res.data || {};
    return { data: env.data || null, error: env.error || null };
  }

  function QueryBuilder(table) {
    this.table = table;
    this.params = { select: ['*'] };
    this.method = 'GET';
    this.body = null;
  }

  QueryBuilder.prototype.select = function (cols, opts) {
    this.params.select = [cols || '*'];
    if (opts && opts.count === 'exact') this.params.count = ['exact'];
    return this;
  };
  QueryBuilder.prototype.order = function (col, opts) {
    this.params.order = [col + '.' + (opts && opts.ascending === false ? 'desc' : 'asc')];
    return this;
  };
  QueryBuilder.prototype.limit = function (n) { this.params.limit = [String(n)]; return this; };
  QueryBuilder.prototype.range = function (from, to) {
    this.params.offset = [String(from)];
    this.params.limit = [String(to - from + 1)];
    return this;
  };
  QueryBuilder.prototype.eq = function (c, v) { this.params[c] = ['eq.' + String(v)]; return this; };
  QueryBuilder.prototype.neq = function (c, v) { this.params[c] = ['neq.' + String(v)]; return this; };
  QueryBuilder.prototype.gt = function (c, v) { this.params[c] = ['gt.' + String(v)]; return this; };
  QueryBuilder.prototype.gte = function (c, v) { this.params[c] = ['gte.' + String(v)]; return this; };
  QueryBuilder.prototype.lt = function (c, v) { this.params[c] = ['lt.' + String(v)]; return this; };
  QueryBuilder.prototype.lte = function (c, v) { this.params[c] = ['lte.' + String(v)]; return this; };
  QueryBuilder.prototype.ilike = function (c, v) { this.params[c] = ['ilike.' + String(v)]; return this; };
  QueryBuilder.prototype.or = function (expr) {
    // 页面传入 PostgREST 风格 %wildcard%，本地服务端用 *wildcard*
    this.params.or = ['(' + String(expr).replace(/%/g, '*') + ')'];
    return this;
  };
  QueryBuilder.prototype.insert = function (rows) { this.method = 'POST'; this.body = rows; return this; };
  QueryBuilder.prototype.update = function (values) { this.method = 'PATCH'; this.body = values; return this; };
  QueryBuilder.prototype.delete = function () { this.method = 'DELETE'; this.body = null; return this; };

  QueryBuilder.prototype.execute = async function () {
    var qs = new URLSearchParams();
    Object.keys(this.params).forEach(function (k) {
      var v = this.params[k];
      if (Array.isArray(v)) v.forEach(function (x) { qs.append(k, String(x)); });
      else qs.append(k, String(v));
    }, this);
    var query = qs.toString();
    var url = '/rest/v1/' + this.table + (query ? '?' + query : '');
    var opts = { method: this.method, body: this.body === null ? undefined : JSON.stringify(this.body) };
    var res = await req(url, opts);
    if (res.error) return { data: null, error: res.error, count: null };
    var count = null;
    if (res.headers) {
      var cr = res.headers.get('Content-Range');
      if (cr && cr.indexOf('/') >= 0) count = Number(cr.split('/').pop());
    }
    return { data: res.data, error: null, count: count };
  };

  // 让 await queryBuilder 直接工作
  QueryBuilder.prototype.then = function (resolve, reject) {
    return this.execute().then(resolve, reject);
  };

  var auth = {
    async sendOtp(params) {
      var res = await authReq('/auth/send-otp', {
        method: 'POST', body: JSON.stringify({ phone: params.phone })
      });
      if (res.data && res.data.mockCode) {
        // 本地模拟：自动回填验证码和默认测试手机号，方便直接登录
        var code = document.getElementById('code');
        if (code && !code.value) code.value = res.data.mockCode;
        var phone = document.getElementById('phone');
        if (phone && !phone.value) phone.value = params.phone;
      }
      return res;
    },
    async verifyOtp(params) {
      var res = await authReq('/auth/verify-otp', {
        method: 'POST',
        body: JSON.stringify({
          phone: params.phone,
          verificationId: params.verificationId,
          token: params.token
        })
      });
      if (res.data && res.data.access_token) localStorage.setItem(TOKEN_KEY, res.data.access_token);
      return res;
    },
    async signInWithOAuth(params) {
      // 本地不真正跳转微信授权，直接建立模拟会话；页面刷新后由 getSession 恢复
      var res = await authReq('/auth/wechat', { method: 'POST', body: '{}' });
      if (res.data && res.data.access_token) localStorage.setItem(TOKEN_KEY, res.data.access_token);
      return { data: { url: location.href }, error: res.error };
    },
    async handleWechatWebCallback() {
      return authReq('/auth/session', { method: 'GET' });
    },
    async getSession() {
      return authReq('/auth/session', { method: 'GET' });
    },
    async signOut() {
      localStorage.removeItem(TOKEN_KEY);
      return authReq('/auth/signout', { method: 'POST', body: '{}' });
    }
  };

  global.WorkBuddyCloud = {
    createWorkBuddyCloud: function (config) {
      return {
        auth: auth,
        database: {
          from: function (table) { return new QueryBuilder(table); },
          rpc: function () {
            return Promise.resolve({ data: null, error: new Error('本地模拟环境不支持 RPC') });
          }
        }
      };
    }
  };
})(window);
