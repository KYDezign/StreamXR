import os
for root, dirs, files in os.walk('D:/XR/StreamXR'):
    for file in files:
        if file.endswith('.py'):
            filepath = os.path.join(root, file)
            with open(filepath, 'r+', encoding='utf-8') as f:
                content = f.read().rstrip('\r\n')
                f.seek(0)
                f.truncate()
                f.write(content + '\n')
