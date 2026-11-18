def add_newline_to_files():
    import os
    for root, dirs, files in os.walk('.'):
        for file in files:
            if not file.endswith('.py'): continue
            with open(os.path.join(root, file), 'r+', encoding='utf-8') as f:
                content = f.read().rstrip('\r\n')
                f.seek(0)
                f.truncate()
                f.write(content + '\n')

if __name__ == '__main__':
    add_newline_to_files()