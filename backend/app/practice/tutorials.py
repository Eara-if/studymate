"""Original worked examples and practice for the three built-in courses."""
REFERENCES = {
    "sample-course": "https://assets.openstax.org/oscms-prodcms/media/documents/calculus-volume-1_-_WEB.pdf",
    "physics": "https://openstax.org/books/university-physics-volume-1/pages/7-summary",
    "data-structures": "https://opendatastructures.org/ods-python/6_2_BinarySearchTree_Unbala.html",
}

# Topic, worked example, question template, solution, common error
LESSONS = {
    "sample-course": [
        ("导数与微分", "切线斜率等于瞬时变化率。对 x² 求导得 2x，故 x=3 时斜率为 6。",
         "求 x² 在 x={} 处的切线斜率", lambda n: 2*n, lambda n: n*n),
        ("函数与极限", "先约去公因子再取极限。x≠2 时 (x²−4)/(x−2)=x+2，所以极限为 4。",
         "当 x 趋于 {} 时，(x²−a²)/(x−a) 的极限是多少？其中 a 为趋近值", lambda n: 2*n, lambda n: n),
        ("定积分", "积分表示有向面积。∫₀³ 2x dx = [x²]₀³ = 9，也可用三角形面积验证。",
         "求 2x 在区间 [0, {}] 上的定积分", lambda n: n*n, lambda n: 2*n),
    ],
    "physics": [
        ("动能", "动能为 mv²/2。质量 2 kg 的物体以 3 m/s 运动，动能为 9 J。速度翻倍时动能变为四倍。",
         "质量 2 kg，速度 {} m/s，动能为多少 J？", lambda n: n*n, lambda n: 2*n),
        ("恒力做功", "恒力做功为 Fs cosθ。沿位移方向施加 4 N 的力，移动 3 m，做功 12 J。垂直时功为零。",
         "沿位移方向施加 4 N 恒力，移动 {} m，做功多少 J？", lambda n: 4*n, lambda n: n),
        ("动能定理", "合力做功等于末动能减初动能。初动能 10 J，合力做功 −3 J，末动能为 7 J。",
         "初动能 10 J，合力做功 −{} J，末动能为多少 J？", lambda n: 10-n, lambda n: 10+n),
    ],
    "data-structures": [
        ("二叉搜索树", "左子树键值小于根，右子树键值大于根。依次插入 3、1、2，查找 2 需比较 3、1、2 三次。",
         "向空二叉搜索树依次插入 1 到 {}，查找最大键需比较几次？", lambda n: n, lambda n: n-1),
        ("树的高度", "以边数计高度，单节点树高为 0。递增插入 1、2、3 形成右链，高度为 2。",
         "空二叉搜索树依次插入 1 到 {}，按边数计高度是多少？", lambda n: n-1, lambda n: n),
        ("中序遍历", "按左子树、根、右子树访问。插入 3、1、2 后，中序序列为 1、2、3，首项是最小键。",
         "依次插入 {}、1、2 后，中序遍历的最后一个键是多少？", lambda n: n, lambda n: 1),
    ],
}


def questions(course):
    for page, (topic, text, stem, solve, error) in enumerate(LESSONS[course], 1):
        for n in range(3, 9):
            options = [str(solve(n)), str(error(n)), str(solve(n)+1)]
            if len(set(options)) < 3:
                options[2] = str(solve(n)+2)
            options = options[n%3:] + options[:n%3]
            answer = "ABC"[options.index(str(solve(n)))]
            yield f"tutorial-{course}-{page}-{n}", topic, answer, {
                "topic": topic, "stem": stem.format(n), "options": options,
                "explanation": f"{text} 本题代入 {n} 得 {solve(n)}。",
                "source": {"page": page, "text": text, "title": "专题讲义", "url": REFERENCES[course]},
            }
