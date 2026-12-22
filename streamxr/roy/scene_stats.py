"""Read-only image measurements for text MCP. Does not perform object identification."""
def measure(path):
    from PIL import Image,ImageStat
    with Image.open(path) as im:
        if im.format not in ('JPEG','PNG','WEBP') or im.width*im.height>14000000:
            raise ValueError("format")
        y=im.convert("L")
        w,h=y.size
        if w<80 or h<48:raise ValueError("too small")
        def meter(nx,ny):
            levels=[]
            for j in range(ny):
                row=[]
                for i in range(nx):
                    stat=ImageStat.Stat(y.crop((i*w//nx,j*h//ny,(i+1)*w//nx,(j+1)*h//ny)))
                    row.append((round(stat.mean[0],1),round(stat.stddev[0],1)))
                levels.append(row)
            return levels
        grid=meter(44,24)
        bands=meter(4,3)
        variation=[round(sum(a[1] for a in row)/len(row),1) for row in grid]
        edges=[round(sum(abs(row[i][0]-row[i-1][0]) for row in grid)/len(grid),1)
               for i in range(1,len(grid[0]))]
        return dict(width=w,height=h,regions_mean_sd=bands,row_contrast=variation,
                    vertical_boundaries=edges,grid_tone=["".join(chr(65+int(a[0]/10)) for a in row)
                                                        for row in grid])
